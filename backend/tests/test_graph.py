import asyncio
import json
import re
import sqlite3
import time
import typing
from dataclasses import dataclass, replace

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.api.chat import sse_event
from app.api.schemas import HadithOut
from app.config import Settings
from app.errors import AppError, ProviderUnavailableError
from app.graph.evidence import for_prompt, refine_evidence
from app.graph.graph import build_graph
from app.graph.intent import wants_explanation, wants_text_only
from app.graph.nodes.generate import _GOES_ON
from app.graph.nodes.grade_documents import decide
from app.graph.nodes.verify import check_statement
from app.graph.service import ChatService
from app.graph.state import ChatState, GraphDeps, fresh_turn
from app.llm.schemas import (
    BestHadiths, ContextualizedQuestion, DocumentGrades, Draft, GeneralAnswer, KnownHadith, OwnWord, OwnWords, Repairs,
    RewrittenQueries, RouteDecision, VerificationResult,
)
from app.retrieval.hybrid import RetrievalResult
from tests.conftest import LONG_TEXT, ROOT


class FakeRetriever:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    async def search(self, queries, filters):
        self.calls.append((queries, filters))
        ids = self.results.pop(0) if self.results else []
        return RetrievalResult([i for i in ids if i not in filters.excluded_ids], True)


PRAISED = {
    "English": "Being steadfast is praised.",
    "Urdu in Urdu script": "صبر کی تعریف کی گئی ہے۔",
    "Hindi in Devanagari script": "सब्र की तारीफ़ की गई है।",
    "Arabic": "الصبر محمود.",
}


EXPLAINING = ("explain", "translate")  # they write an answer too, each with its own prompt


class FakeLlm:
    """Default behaviour is a well-behaved model; tests override single tasks."""

    store = None

    def __init__(self, **overrides):
        self.overrides = overrides
        self.calls = []

    async def structured(self, task, data, schema):
        if task in ("grade_documents", "choose_hadiths"):
            assert not any("id" in row for row in data["hadiths"])  # these see short numbers
            data = {k: self._with_ids(v) if isinstance(v, list) else v for k, v in data.items()}
        self.calls.append((task, data))
        override = self.overrides.get(task, self.overrides.get("generate") if task in EXPLAINING else None)
        if isinstance(override, list):
            override = override.pop(0) if len(override) > 1 else override[0]
        if isinstance(override, Exception):
            raise override
        reply = override if override is not None else getattr(self, task)
        if callable(reply):
            reply = reply(data)
        return reply.numbered(data) if isinstance(reply, Graded) else reply

    def _with_ids(self, rows):
        find = "SELECT hadith_id FROM hadiths WHERE coalesce(nullif(text_en, ''), text_ur, text_ar) = ?"
        texts = [next(text for key, text in row.items() if key != "hadith") for row in rows]
        return [
            {"id": self.store.connection().execute(find, [text]).fetchone()[0]} | row
            for text, row in zip(texts, rows, strict=True)
        ]

    def tasks(self):
        return [task for task, _ in self.calls]

    def given(self, task):
        """The input of every call of one task."""
        return [data for name, data in self.calls if name == task]

    def contextualize(self, data):
        return ContextualizedQuestion(standalone_question=data["latest_message"])

    def route(self, data):
        return RouteDecision(route="hadith_topic", query_en="patience", query_ur="صبر")

    def general_answer(self, data):
        return GeneralAnswer(answer="Hello there", needs_retrieval=False)

    def grade_documents(self, data):
        return graded("relevant", True)(data)

    def choose_hadiths(self, data):
        return BestHadiths(best=[row["hadith"] for row in data["hadiths"]])

    def own_words(self, data):
        return OwnWords(words=[])

    def rewrite_query(self, data):
        n = len(data["earlier_queries"])
        return RewrittenQueries(query_en=f"new {n}", query_ur="صدمے")

    def generate(self, data):
        return draft(PRAISED[data["answer_language"]], *(row["id"] for row in data["hadiths"]))

    explain = translate = generate

    def repair(self, data):
        return Repairs.model_validate({"statements": [s | {"text": s["text"]} for s in data["statements"]]})

    def verify(self, data):
        rows = [{"statement": s["statement"], "verdict": "right", "helps": True} for s in data["statements"]]
        return VerificationResult.model_validate({"checks": rows})


@dataclass
class Graded:
    """Grades by hadith id. The model itself answers with the numbers that it was given."""

    sufficient: bool
    topic_named: bool
    by_id: dict

    def numbered(self, data):
        numbers = {row["id"]: row["hadith"] for row in data["hadiths"] + data.get("already_kept", [])}
        rows = [{"hadith": numbers.get(i, 99), "grade": grade} for i, grade in self.by_id.items()]
        return DocumentGrades(
            grades=rows, sufficient=self.sufficient, asked_about="patience",
            mentioned_in=[row["hadith"] for row in rows][:3] if self.topic_named else [],
            missing="" if self.sufficient else "its reward",
        )


def grades(sufficient, topic_named=True, **by_id):
    return Graded(sufficient, topic_named, by_id)


def graded(grade, sufficient=False, topic_named=True):
    """The same grade for every hadith."""
    return lambda data: Graded(sufficient, topic_named, {row["id"]: grade for row in data["hadiths"]})


def draft(text, *ids):
    return Draft.model_validate({"statements": [{"text": text, "hadith_ids": list(ids)}]})


def verdict(*verdicts, strays=()):
    """One verdict for each statement of the draft, from the first on. Strays do not help to answer."""
    rows = [
        {"statement": n, "correction": "" if v == "right" else "The hadith says it differently: fix it.",
         "verdict": v, "helps": n not in strays}
        for n, v in enumerate(verdicts, 1)
    ]
    return VerificationResult.model_validate({"checks": rows})


class Harness:
    def __init__(self, store, retriever, llm, **changes):
        changes.setdefault("enabled_collections", "bukhari,muslim,abudawud")
        self.retriever, self.llm = retriever, llm
        llm.store = store
        settings = Settings(_env_file=None, **changes)
        self.graph = build_graph(GraphDeps(store, retriever, llm, settings), InMemorySaver())
        self.chat = ChatService(self.graph, store)

    async def ask(self, text, thread="t"):
        return await self.chat.answer(thread, text)

    async def state(self, thread="t"):
        return (await self.graph.aget_state({"configurable": {"thread_id": thread}})).values


@pytest.fixture
def make(store):
    def build(*results, llm=None, **changes):
        return Harness(store, FakeRetriever(*results), llm or FakeLlm(), **changes)
    return build


# --- routing -----------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["Bukhari 1 dikhao", "Bukhari 1", "show me Bukhari 1", "بخاری 1", "bukhari hadees number 1"])
async def test_exact_lookup_uses_no_llm_and_no_search(make, text):
    h = make()
    reply = await h.ask(text)
    assert reply.route == "exact_lookup" and reply.status == "answered"
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:1"]
    assert h.llm.calls == [] and h.retriever.calls == []


async def test_lookup_variants_missing_and_disabled(make):
    h = make()
    assert len((await h.ask("Muslim 2564")).hadiths) == 3
    missing = await h.ask("Bukhari 99999", "b")
    assert missing.status == "not_found" and missing.hadiths == []
    limited = make(enabled_collections="bukhari")
    assert (await limited.ask("Muslim 2564")).status == "not_found"


async def test_fabricated_lookup_warns(make):
    reply = await make().ask("Abu Dawud 4")
    assert reply.notices[0].startswith("WARNING") and reply.hadiths[0].authenticity == "mawdu"


async def test_explain_reference_skips_crag(make):
    h = make()
    reply = await h.ask("Explain Bukhari 1")
    assert sorted(h.llm.tasks()) == ["explain", "verify"] and h.retriever.calls == []
    assert reply.answer[0].citations == ["bukhari:1"]


def test_intent_words():
    assert wants_text_only("dikhao") and wants_text_only("") and not wants_text_only("wazahat karo")
    assert wants_explanation("is ki wazahat karo") and wants_explanation("Explain")
    assert not wants_explanation("explain how this differs from fasting")


@pytest.mark.parametrize("text", ["Hello", "solve 12 x 8"])
async def test_general_makes_no_retrieval(make, text):
    h = make(llm=FakeLlm(route=RouteDecision(route="general")))
    reply = await h.ask(text)
    assert reply.status == "general" and h.retriever.calls == [] and reply.hadiths == []


@pytest.mark.parametrize(
    "answer",
    [GeneralAnswer(answer="", needs_retrieval=True), GeneralAnswer(answer="See Bukhari 1", needs_retrieval=False)],
)
async def test_misrouted_religious_question_goes_back_to_retrieval(make, answer):
    h = make(["bukhari:2"], llm=FakeLlm(route=RouteDecision(route="general"), general_answer=answer))
    reply = await h.ask("What about being patient?")
    assert len(h.retriever.calls) == 1 and reply.route == "hadith_topic" and reply.status == "answered"
    assert "See Bukhari" not in reply.model_dump_json()


async def test_a_general_reply_in_mixed_scripts_is_asked_for_again(make):
    replies = [GeneralAnswer(answer=text, needs_retrieval=False) for text in ("Main theek 好", "Main theek hoon")]
    h = make(llm=FakeLlm(route=RouteDecision(route="general"), general_answer=replies))
    assert (await h.ask("Aap kaise hain?")).answer[0].text == "Main theek hoon"
    assert h.llm.given("general_answer")[1]["foreign_words"] == ["好"]
    wanted = FakeLlm(route=RouteDecision(route="general"), general_answer=GeneralAnswer(answer="It is 水", needs_retrieval=False))
    assert (await make(llm=wanted).ask("Water in Chinese?")).answer[0].text == "It is 水"


async def test_router_failure_means_hadith_topic(make):
    h = make(["bukhari:2"], llm=FakeLlm(route=ProviderUnavailableError()))
    assert (await h.ask("patience")).route == "hadith_topic"
    assert h.retriever.calls[0][0].en == "patience"


async def test_fatwa_always_carries_the_disclaimer(make):
    h = make(["bukhari:2"], llm=FakeLlm(route=RouteDecision(route="fatwa")))
    reply = await h.ask("Kya meri talaq ho gayi?", "x")
    assert any("fatwa nahi" in n for n in reply.notices)
    assert all(h.llm.given(task)[0]["is_fatwa_question"] for task in ("generate", "verify"))


async def test_filters_reach_search_and_survive_rewrites(make):
    decision = RouteDecision(route="hadith_topic", collections=["bukhari"], query_en="a", query_ur="b")
    h = make([], [], [], llm=FakeLlm(route=decision))
    await h.ask("sabr par sirf Bukhari se")
    assert [call[1].collections for call in h.retriever.calls] == [("bukhari",)] * 3


async def test_unavailable_collection_and_unknown_chapter(make):
    h = make(llm=FakeLlm(route=RouteDecision(route="hadith_topic", collections=["nasai"])))
    reply = await h.ask("patience from Nasai")
    assert reply.status == "not_found" and "not available" in reply.notices[0]
    named = FakeLlm(route=RouteDecision(route="hadith_topic", chapter="zzz"))
    assert "chapter" in (await make(["bukhari:2"], llm=named).ask("patience from the chapter zzz")).notices[0]
    # The router names a chapter for many topics. Without being asked, it must not narrow the search.
    h = make(["bukhari:2"], llm=named)
    assert (await h.ask("hadith on patience")).notices == [] and h.retriever.calls[0][1].books is None


# --- CRAG --------------------------------------------------------------------------------


def test_crag_state_is_decided_in_code():
    assert decide(["relevant", "irrelevant"], True) == "correct"
    assert decide(["relevant"], False) == "ambiguous"
    assert decide(["partial"], True) == "ambiguous"
    assert decide(["irrelevant"], True) == "incorrect"
    assert decide([], True) == "incorrect"


async def test_correct_first_time(make):
    h = make(["bukhari:2", "bukhari:3"])
    reply = await h.ask("patience")
    assert h.llm.tasks()[:3] == ["route", "grade_documents", "generate"]
    assert sorted(h.llm.tasks()[3:]) == ["verify"]
    assert reply.status == "answered" and reply.notices == []


async def test_ambiguous_keeps_and_merges(make):
    llm = FakeLlm(grade_documents=[
        grades(False, **{"bukhari:2": "partial", "bukhari:1": "irrelevant"}),
        grades(True, **{"bukhari:2": "partial", "bukhari:3": "relevant"}),
    ])
    h = make(["bukhari:2", "bukhari:1"], ["bukhari:1", "bukhari:3"], llm=llm)
    reply = await h.ask("patience")
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:3", "bukhari:2"]
    assert h.retriever.calls[1][1].excluded_ids == ("bukhari:1",)
    assert h.retriever.calls[1][0].en == "new 1"
    assert h.llm.given("rewrite_query")[0]["still_missing"] == "its reward"


async def test_rewrite_loop_stops_and_reports_not_found(make):
    h = make(["bukhari:1"], ["bukhari:2"], ["bukhari:3"], ["bukhari:7"], llm=FakeLlm(grade_documents=graded("irrelevant")))
    reply = await h.ask("Sabr par hadith")
    assert len(h.retriever.calls) == 3 and h.llm.tasks().count("rewrite_query") == 2
    assert reply.status == "not_found" and reply.hadiths == [] and "nahi mili" in reply.answer[0].text
    assert "generate" not in h.llm.tasks()


async def test_attempts_used_with_partial_evidence_adds_notice(make):
    reply = await make(["bukhari:2"], llm=FakeLlm(grade_documents=graded("partial"))).ask("patience")
    assert reply.status == "answered" and "incomplete" in reply.notices[0]


async def test_topic_not_in_any_hadith_is_said_first_by_code(make):
    grade = graded("partial", True, topic_named=False)
    h = make(["bukhari:2"], llm=FakeLlm(grade_documents=grade))
    reply = await h.ask("Hadith about vaccines")
    assert reply.status == "answered" and len(reply.answer) == 2 and reply.answer[0].citations == []
    assert "do not mention" in reply.answer[0].text and reply.answer[0].text in reply.notices
    assert not any("incomplete" in n for n in reply.notices)
    assert dict(h.llm.calls)["generate"]["topic_named"] is False
    assert dict(h.llm.calls)["verify"]["topic_named"] is False

    failing = FakeLlm(grade_documents=grade, verify=verdict("not_stated"))
    reply = await make(["bukhari:2"], llm=failing).ask("Hadith about vaccines")
    assert reply.status == "evidence_only" and any("do not mention" in n for n in reply.notices)


async def test_grader_cannot_add_or_skip_hadiths(make):
    llm = FakeLlm(grade_documents=grades(True, **{"bukhari:2": "relevant", "invented:9": "relevant"}))
    h = make(["bukhari:2", "bukhari:3"], llm=llm)
    reply = await h.ask("patience")
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:2"]
    assert (await h.state())["rejected_ids"] == ["bukhari:3"]


async def test_later_rounds_grade_only_new_hadiths(make):
    llm = FakeLlm(grade_documents=[
        grades(False, **{"bukhari:2": "partial"}),
        grades(True, topic_named=False, **{"bukhari:3": "relevant"}),
    ])
    h = make(["bukhari:2"], ["bukhari:3"], llm=llm)
    reply = await h.ask("patience")
    second = [data for task, data in h.llm.calls if task == "grade_documents"][1]
    assert [x["id"] for x in second["hadiths"]] == ["bukhari:3"]
    assert [x["id"] for x in second["already_kept"]] == ["bukhari:2"]
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:3", "bukhari:2"]
    assert (await h.state())["topic_named"] is True  # the first round had already found it


async def test_many_hadiths_are_graded_in_batches_and_the_rest_is_offered(make):
    ids = ["bukhari:2", "bukhari:3", "bukhari:7", "abudawud:2"]
    h = make(ids, grading_batch=3, max_evidence=2)
    reply = await h.ask("patience")
    sizes = [len(data["hadiths"]) for task, data in h.llm.calls if task == "grade_documents"]
    assert sizes == [3, 1]
    shown, more = ([x.hadith_id for x in part] for part in (reply.hadiths, reply.more_hadiths))
    assert len(shown) == 2 and sorted(shown + more) == sorted(ids)
    given = dict(h.llm.calls)["generate"]["hadiths"]
    assert [x["id"] for x in given] == shown  # the writer never sees the others


async def test_enough_relevant_hadiths_need_no_further_search(make):
    h = make(["bukhari:2", "bukhari:3"], llm=FakeLlm(grade_documents=graded("relevant")), max_evidence=2)
    await h.ask("patience")
    assert len(h.retriever.calls) == 1


async def test_router_searches_reach_the_retriever(make):
    decision = RouteDecision(route="hadith_topic", query_en="a", query_ur="ب", other_hadiths=[KnownHadith(arabic="الصبر ضياء abc", english=e) for e in "bcdefg"])
    h = make(["bukhari:2"], llm=FakeLlm(route=decision))
    await h.ask("patience")
    assert h.retriever.calls[0][0].more == tuple(("الصبر ضياء", e) for e in "bcdef")


async def test_naming_the_topic_needs_a_kept_hadith(make):
    rows = [{"hadith": 1, "grade": "partial"}, {"hadith": 2, "grade": "irrelevant"}]
    wrong = DocumentGrades(grades=rows, sufficient=True, asked_about="cars", mentioned_in=[2, 99])
    reply = await make(["bukhari:2", "bukhari:3"], llm=FakeLlm(grade_documents=wrong)).ask("cars")
    assert any("do not mention" in n for n in reply.notices)


async def test_router_tells_whether_the_topic_is_modern(make):
    """Only then does a relevant hadith speak about something else, whatever the grader says."""
    decision = RouteDecision(route="hadith_topic", query_en="coins", modern=True)
    h = make(["bukhari:2"], llm=FakeLlm(route=decision))
    reply = await h.ask("Hadith about cryptocurrency")
    assert (await h.state())["topic_named"] is False and "do not mention" in reply.answer[0].text
    overlooked = make(["bukhari:2"], llm=FakeLlm(grade_documents=graded("relevant", True, topic_named=False)))
    reply = await overlooked.ask("patience")
    assert reply.notices == [] and h.llm.tasks().count("route") == 1


SIX = ["bukhari:1", "bukhari:2", "bukhari:3", "bukhari:7", "abudawud:1", "abudawud:2"]


async def test_all_direct_hadiths_are_read_side_by_side_before_some_are_shown(make):
    llm = FakeLlm(grade_documents=graded("direct", True), choose_hadiths=BestHadiths(best=[3, 99, 3, 4], also=[2], repeats=[4]))
    h = make(SIX, llm=llm, grading_batch=2)
    reply = await h.ask("patience")
    given = [row["id"] for row in llm.given("choose_hadiths")[0]["hadiths"]]
    weak = [i for i in SIX if h.llm.store.get_many([i])[0].authenticity in ("daif", "disputed", "mawdu", "ungraded")]
    assert weak and given == [i for i in SIX if i not in weak] + weak
    assert [x.hadith_id for x in reply.hadiths] == [given[2], given[1]]
    assert {x.hadith_id for x in reply.more_hadiths} == set(SIX) - set(given[1:3])


@pytest.mark.parametrize("failure", [ProviderUnavailableError(), TimeoutError(), BestHadiths(best=[])])
async def test_without_a_comparison_the_grades_decide(make, failure):
    llm = FakeLlm(grade_documents=graded("relevant", True), choose_hadiths=failure)
    reply = await make(SIX, llm=llm).ask("patience")
    assert {x.hadith_id for x in reply.hadiths} == set(SIX)


async def test_only_direct_answers_are_compared_if_there_are_enough(make):
    async def shown(direct, best):
        given = {i: "relevant" for i in SIX} | dict.fromkeys(direct, "direct")
        llm = FakeLlm(grade_documents=grades(True, **given), choose_hadiths=BestHadiths(best=best))
        reply = await make(SIX, llm=llm).ask("patience")
        return [row["id"] for row in llm.given("choose_hadiths")[0]["hadiths"]], [x.hadith_id for x in reply.hadiths]

    direct = SIX[:4]
    given, chosen = await shown(direct, [2, 1])
    assert set(given) == set(direct) and chosen == [given[1], given[0]]
    # With too few of them the others are compared as well.
    given, chosen = await shown(direct[:2], [3, 2])
    assert set(given[:2]) == set(direct[:2]) and len(given) == 6 and chosen == [given[2], given[1]]


async def test_a_hadith_that_the_answer_does_not_use_is_only_offered(make):
    llm = FakeLlm(generate=TWO, verify=verdict("right", "changed"), repair=ProviderUnavailableError())
    reply = await make(["bukhari:1", "bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [s.citations for s in reply.answer] == [["bukhari:2"]]
    # The writer had something to say about the second one, so it stays although the sentence did not pass.
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:2", "bukhari:3"]
    assert [x.hadith_id for x in reply.more_hadiths] == ["bukhari:1"]
    # Without an answer, and for hadiths that the user named, everything stays.
    silent = await make(["bukhari:1", "bukhari:2"], llm=FakeLlm(generate=ProviderUnavailableError())).ask("patience")
    assert len(silent.hadiths) == 2 and not silent.answer
    named = await make(llm=FakeLlm(generate=draft("It praises patience.", "bukhari:2"))).ask("Explain Bukhari 2 and Bukhari 3")
    assert len(named.hadiths) == 2


async def test_three_hadiths_need_no_comparison(make):
    llm = FakeLlm(grade_documents=graded("direct", True))
    assert len((await make(SIX[:3], llm=llm).ask("patience")).hadiths) == 3 and "choose_hadiths" not in llm.tasks()


async def test_a_hadith_that_points_at_another_one_is_explained_with_it(make):
    h = make()
    h.llm.store.pointers["bukhari:3"] = "bukhari:2"
    reply = await h.ask("explain bukhari 3")
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:3", "bukhari:2"]
    assert any("also narrated" in n for n in reply.hadiths[0].notices) and not reply.hadiths[1].notices
    given = h.llm.given("explain")[0]["hadiths"]
    assert "bukhari:2" in given[0]["note"] and "note" not in given[1]
    alone = await h.ask("bukhari 3 dikhao", "other")  # only the text: nothing has to be explained
    assert [x.hadith_id for x in alone.hadiths] == ["bukhari:3"]


async def test_grader_sees_full_text(make):
    h = make(["bukhari:4"], ["bukhari:2"])
    await h.ask("fasting")
    seen = h.llm.given("grade_documents")[0]["hadiths"][0]
    assert seen["english"] == LONG_TEXT
    # One whole language is enough to see what a hadith is about.
    await h.ask("patience")
    assert set(h.llm.given("grade_documents")[1]["hadiths"][0]) == {"id", "hadith", "english"}


@pytest.mark.parametrize("text, ruling", [
    ("Is music haram?", True),
    ("کیا بھول کر کھانے سے روزہ ٹوٹ جاتا ہے؟", True),
    ("Kya aurat akeli safar kar sakti hai?", True),
    ("What do hadiths say about music?", False),
    ("پڑوسی کے کیا حقوق ہیں؟", False),
    ("Munafiq ki nishaniyan kya hain?", False),
])
async def test_a_question_about_a_ruling_always_carries_the_note(make, text, ruling):
    reply = await make(["bukhari:2"]).ask(text)  # this router always says hadith_topic
    assert (reply.route == "fatwa") is ruling


# --- whole hadith in, whole hadith out --------------------------------------------------


def test_refine_drops_whole_records_only():
    rows = [("p", "partial"), ("x", "irrelevant"), ("a", "relevant"), ("b", "relevant")]
    counts = {"a": 50, "b": 40, "p": 30, "x": 1}
    singles = [["p"], ["a"], ["b"]]
    assert refine_evidence(rows, singles, counts, 6, 1000) == ["a", "b", "p"]
    assert refine_evidence(rows, singles, counts, 6, 95) == ["a", "b"]
    assert refine_evidence(rows, singles, counts, 6, 10) == ["a"]  # alone over budget: kept whole
    assert refine_evidence(rows, singles, counts, 2, 1000) == ["a", "b"]
    assert refine_evidence(rows, [["a", "b"], ["p"]], counts, 2, 1000) == ["a", "p"]
    # A weak report comes after the stronger ones that answer as directly, but before the partial ones.
    more = [("a", "relevant"), ("b", "relevant"), ("p", "partial")]
    assert refine_evidence(more, singles, counts, 6, 1000, weak_ids={"a"}) == ["b", "a", "p"]
    more = [("a", "relevant"), ("b", "relevant"), ("c", "relevant"), ("p", "partial")]
    alone, few = [[i] for i in "abcp"], dict.fromkeys("abcp", 1)
    assert refine_evidence(more, alone, few, 6, 1000, weak_ids={"a"}) == ["b", "c", "a"]
    assert refine_evidence(more, alone, few, 6, 1000, other_ids={"c"}, weak_ids={"c"}) == ["a", "c", "b"]
    assert refine_evidence(more, alone, few, 6, 1000, other_ids={"b", "c"}, weak_ids={"b"}) == ["a", "c", "b"]
    assert refine_evidence(more, alone, few, 6, 1000, weak_ids=set("abcp")) == ["a", "b", "c"]
    # The one that answers exactly this question comes first, also if it is weak.
    exact = [("a", "relevant"), ("b", "direct"), ("c", "direct"), ("p", "partial")]
    assert refine_evidence(exact, alone, few, 6, 1000, weak_ids={"b"}) == ["c", "b", "a"]
    for budget in range(1, 200, 7):
        assert set(refine_evidence(rows, singles, counts, 6, budget)) <= {"a", "b", "p"}


async def test_longest_hadith_passes_through_unchanged(make):
    reply = await make(["bukhari:4", "bukhari:2"], evidence_word_budget=100).ask("fasting")
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:4"]
    assert reply.hadiths[0].text_en == LONG_TEXT


async def test_longest_real_hadith_passes_through_unchanged():
    path = ROOT / "data" / "hadith.sqlite"
    if not path.exists():
        pytest.skip("corpus not built")
    from app.db.hadith_store import HadithStore

    db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    row = db.execute(
        "SELECT hadith_id, text_ar, text_en, text_ur FROM hadiths ORDER BY"
        " length(coalesce(text_ar,'')) + length(coalesce(text_en,'')) + length(coalesce(text_ur,'')) DESC"
    ).fetchone()
    db.close()
    store = HadithStore(path)
    h = Harness(store, FakeRetriever([row[0]]), FakeLlm())
    reply = await h.ask("patience")
    shown = reply.hadiths[0]
    assert (shown.hadith_id, shown.text_ar, shown.text_en, shown.text_ur) == row
    given = dict(h.llm.calls)["generate"]["hadiths"][0]
    assert (given.get("english"), given.get("urdu"), given.get("arabic")) == (row[2], row[3], row[1])
    store.close()


# --- verification ------------------------------------------------------------------------


TWO = Draft.model_validate({"statements": [
    {"text": "Being steadfast is praised.", "hadith_ids": ["bukhari:2"]},
    {"text": "Something nobody said.", "hadith_ids": ["bukhari:3"]},
]})  # fmt: skip


async def test_only_the_statement_with_a_problem_is_written_again(make):
    better = Repairs.model_validate({"statements": [
        {"statement": 2, "text": "Allah helps who tries.", "hadith_ids": ["bukhari:3"]},
        {"statement": 1, "text": "Nobody asked for this.", "hadith_ids": ["bukhari:2"]},
    ]})
    llm = FakeLlm(generate=TWO, repair=better, verify=[verdict("right", "changed"), verdict("right", "right")])
    h = make(["bukhari:2", "bukhari:3"], llm=llm)
    reply = await h.ask("patience")
    assert [s.text for s in reply.answer] == ["Being steadfast is praised.", "Allah helps who tries."]
    assert llm.tasks().count("generate") == llm.tasks().count("repair") == 1 and reply.notices == []
    asked = llm.given("repair")[0]
    assert [s["statement"] for s in asked["statements"]] == [2] and "fix it" in asked["statements"][0]["problem"]
    assert asked["other_statements"] == ["Being steadfast is praised."]
    assert [x["id"] for x in asked["hadiths"]] == ["bukhari:3"]
    # What had passed is not checked a second time.
    assert [[s["statement"] for s in d["statements"]] for d in llm.given("verify")] == [[1, 2], [2]]


async def test_an_answer_beside_the_question_is_written_again_as_a_whole(make):
    llm = FakeLlm(verify=[verdict("changed", strays=[1]), verdict("right")])
    h = make(["bukhari:2"], llm=llm)
    assert (await h.ask("patience")).status == "answered"
    again = llm.given("generate")[1]
    assert "No statement answers" in again["feedback"] and "fix it" in again["feedback"]
    assert again["previous_statements"][0]["text"] == "Being steadfast is praised."
    assert "repair" not in llm.tasks()


async def test_one_repair_hears_every_problem(make):
    copied = draft(" ".join(LONG_TEXT.split()[:22]), "bukhari:4")
    good = Repairs.model_validate({"statements": [{"statement": 1, "text": "Fasting is praised.", "hadith_ids": ["bukhari:4"]}]})
    llm = FakeLlm(generate=copied, repair=good, verify=[verdict("changed"), verdict("right")])
    assert (await make(["bukhari:4"], llm=llm).ask("fasting")).status == "answered"
    problems = [s["problem"] for data in llm.given("repair") for s in data["statements"]]
    assert len(problems) == 1 and "word for word" in problems[0] and "fix it" in problems[0]


async def test_a_copied_draft_never_passes(make):
    h = make(["bukhari:4"], llm=FakeLlm(generate=draft(" ".join(LONG_TEXT.split()[:22]), "bukhari:4")))
    reply = await h.ask("fasting")
    assert reply.status == "evidence_only" and reply.answer == []


@pytest.mark.parametrize("route, status", [("hadith_topic", "answered"), ("fatwa", "evidence_only")])
async def test_only_verified_statements_survive_a_second_failure(make, route, status):
    decision = RouteDecision(route=route, query_en="patience", query_ur="صبر")
    llm = FakeLlm(generate=TWO, verify=verdict("right", "not_stated"), route=decision)
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert reply.status == status
    assert not any("nobody" in s.text for s in reply.answer)
    if status == "answered":
        assert [s.text for s in reply.answer] == ["Being steadfast is praised."]
        assert any("left out" in n for n in reply.notices)


@pytest.mark.parametrize("task, bad", [
    ("verify", verdict("not_stated")), ("verify", verdict()), ("verify", ProviderUnavailableError()),
    ("verify", verdict("right", strays=[1])),
])
async def test_second_failure_withholds_the_draft(make, task, bad):
    h = make(["bukhari:2"], llm=FakeLlm(**{task: bad}))
    reply = await h.ask("patience")
    assert h.llm.tasks().count("generate") + h.llm.tasks().count("repair") == 2
    assert reply.status == "evidence_only" and reply.answer == [] and reply.hadiths[0].hadith_id == "bukhari:2"


async def test_a_busy_provider_still_leaves_the_hadiths(make):
    h = make(["bukhari:2"], llm=FakeLlm(generate=ProviderUnavailableError()))
    reply = await h.ask("Sabr par hadith")
    assert reply.status == "evidence_only" and [x.hadith_id for x in reply.hadiths] == ["bukhari:2"]
    assert [n for n in reply.notices if "masroof" in n] and not any("Tasdeeq" in n for n in reply.notices)
    assert h.llm.tasks().count("generate") == 1  # asking again at once would only add to the wait


async def test_verified_statements_survive_a_failed_repair(make):
    llm = FakeLlm(generate=TWO, verify=verdict("right", "not_stated"), repair=ProviderUnavailableError())
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert reply.status == "answered" and [s.text for s in reply.answer] == ["Being steadfast is praised."]
    assert any("left out" in n for n in reply.notices)


async def test_invented_id_never_reaches_the_user(make):
    h = make(["bukhari:2"], llm=FakeLlm(generate=draft("Being steadfast is praised.", "bukhari:777")))
    reply = await h.ask("patience")
    assert reply.status == "evidence_only" and "verify" not in h.llm.tasks()


async def test_statements_are_compared_in_small_groups_with_their_own_hadiths(make):
    ids = ["bukhari:2", "bukhari:3", "bukhari:7", "abudawud:2"]
    four = Draft.model_validate({"statements": [{"text": f"صبر {n}", "hadith_ids": [i]} for n, i in enumerate(ids)]})
    h = make(ids, llm=FakeLlm(generate=four))
    assert len((await h.ask("صبر کیا ہے؟")).answer) == 4
    groups = h.llm.given("verify")
    assert [[s["statement"] for s in g["statements"]] for g in groups] == [[1, 2, 3], [4]]
    assert [[x["id"] for x in g["hadiths"]] for g in groups] == [ids[:3], ids[3:]]


async def test_a_statement_that_was_not_compared_does_not_pass(make):
    llm = FakeLlm(generate=TWO, verify=verdict("right"))  # it forgets the second one
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [s.text for s in reply.answer] == ["Being steadfast is praised."]


async def test_the_writer_is_told_what_is_wrong_even_if_the_checker_only_names_its_verdict(make):
    short = VerificationResult.model_validate({"checks": [{"statement": 1, "correction": "condition_missing", "verdict": "condition_missing"}]})
    llm = FakeLlm(verify=[short, verdict("right")])
    assert (await make(["bukhari:2"], llm=llm).ask("patience")).status == "answered"
    assert "condition or limit" in llm.given("repair")[0]["statements"][0]["problem"]


async def test_the_same_thing_is_not_said_twice(make):
    longer = "Being steadfast is praised, and Allah is with those who are steadfast."
    again = Draft.model_validate({"statements": [
        {"text": "Being steadfast is praised.", "hadith_ids": ["bukhari:2"]},
        {"text": longer, "hadith_ids": ["bukhari:2", "bukhari:3"]},
        {"text": "Being steadfast is praised.", "hadith_ids": ["bukhari:7"]},  # another hadith says it too
    ]})
    reply = await make(["bukhari:2", "bukhari:3", "bukhari:7"], llm=FakeLlm(generate=again)).ask("patience")
    assert [s.citations for s in reply.answer] == [["bukhari:2", "bukhari:3"], ["bukhari:7"]]


async def test_checker_is_shown_the_words_that_no_hadith_contains(make):
    draft = {"statements": [{"text": "صبر کرنے والا بلی کو پسند ہے۔", "hadith_ids": ["bukhari:2"]}]}
    h = make(["bukhari:2"], llm=FakeLlm(generate=Draft.model_validate(draft)))
    await h.ask("صبر کیا ہے؟")
    sent = h.llm.given("verify")[0]["statements"][0]
    assert "بلی" in sent["new_words"] and "صبر" not in sent["new_words"]
    english = make(["bukhari:2"])
    await english.ask("patience")
    assert "new_words" not in english.llm.given("verify")[0]["statements"][0]


async def test_a_word_that_does_not_fit_is_a_slip_whatever_the_verdict(make):
    """The model reads "cough" as "sneeze" in the sentence, but not when it looks at the word alone."""
    word = {"word": "کھانسی", "english": "cough", "hadith_has": "sneezing", "fits": False}
    overlooked = {"checks": [{"statement": 1, "verdict": "right", "new_words": [word]}]}
    llm = FakeLlm(verify=[VerificationResult.model_validate(overlooked), verdict("right")])
    reply = await make(["bukhari:2"], llm=llm).ask("patience")
    assert reply.status == "answered" and llm.tasks().count("repair") == 1
    assert '"کھانسی" means "cough", but the hadith says "sneezing".' in str(llm.given("repair")[0])
    # A remark names no other word, so there is nothing to correct.
    word["hadith_has"] = "The hadith does not use this word, it only describes what happens there."
    llm = FakeLlm(verify=VerificationResult.model_validate(overlooked))
    reply = await make(["bukhari:2"], llm=llm).ask("patience")
    assert reply.status == "answered" and "repair" not in llm.tasks()


async def test_statements_beside_the_question_are_left_out(make):
    llm = FakeLlm(generate=TWO, verify=verdict("right", "changed", strays=[2]))
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [s.text for s in reply.answer] == ["Being steadfast is praised."] and "repair" not in llm.tasks()
    # The user named these hadiths, so nothing that they say is beside the question.
    llm = FakeLlm(generate=TWO, verify=verdict("right", "right", strays=[2]))
    named = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("Explain Bukhari 2 and Bukhari 3")
    assert named.route == "exact_lookup" and len(named.answer) == 2


def test_code_checks(store):
    hadiths = store.get_many(["bukhari:4", "bukhari:2"])
    def problems(text, ids=("bukhari:2",), language="en", question=""):
        return check_statement(text, ids, hadiths, language, question)
    assert problems("Patience matters most at the start.") == []
    assert problems("Fine", ()) and problems("Fine", ("x:1",))
    assert problems("As in Sahih Muslim 9 it is said") and not problems("As in Bukhari 2 it is said")
    # The feedback names the repeated words, so the next draft can avoid them.
    copied = " ".join(LONG_TEXT.split()[:22])
    assert "zebra" not in problems(f"Zebra {copied} zebra")[0]
    assert problems("This report is hasan sahih.") and problems("اس حدیث کو حسن صحیح قرار دیا گیا", language="ur")
    assert not problems("The strong should help a weak person.")


@pytest.mark.parametrize("language, text", [
    ("ur", "یہ گناہ 類 ہے"), ("ur", "انہیں ابدالife ملے گی"), ("ur", "یہ दाढी ہے"), ("ur", "پেট بھر کھانا"),
    ("en", "This is گناہ"), ("en", "A прayer"), ("hi", "यह 類 है"), ("hi", "यह گناہ है"), ("ar", "هذا ऐसा"),
    ("ar", "یہ گناہ ہے"),
])  # fmt: skip
def test_letters_of_another_script_are_a_problem_in_every_language(store, language, text):
    hadiths = store.get_many(["bukhari:2"])
    assert "mixes scripts" in check_statement(text, ["bukhari:2"], hadiths, language)[0]


@pytest.mark.parametrize("language, text, question", [
    ("ur", "نبی کریم ﷺ نے 3 بار فرمایا، «صبر»۔", ""), ("en", "The Prophet ﷺ praised the Qurʾān - 3 times.", ""),
    ("hi", "नबी ﷺ ने सब्र की तारीफ़ की।", ""), ("ur", "احادیث میں YouTube کا ذکر نہیں ہے۔", "kya youtube dekhna jaiz hai"),
])
def test_words_of_the_question_and_honorifics_are_fine(store, language, text, question):
    assert check_statement(text, ["bukhari:2"], store.get_many(["bukhari:2"]), language, question) == []


# --- Roman Urdu --------------------------------------------------------------------------


async def test_roman_urdu_is_understood_once_and_written_last(make):
    decision = RouteDecision(
        route="hadith_topic", meaning="What do hadiths say about a father's anger?",
        query_en="father's anger", query_ur="صبر", topic_en="father",
    )
    h = make(["bukhari:2"], llm=FakeLlm(route=decision))
    reply = await h.ask("Walid ki narazgi ke baare mein hadith")
    for task in ("grade_documents", "generate", "verify"):
        assert h.llm.given(task)[0]["question"] == "What do hadiths say about a father's anger?"
    assert h.llm.given("generate")[0]["answer_language"] == "Urdu in Urdu script"
    urdu = PRAISED["Urdu in Urdu script"]
    assert h.llm.given("verify")[0]["statements"][0]["text"] == urdu  # what is checked is Urdu script
    assert [s.text for s in reply.answer] == ["Sabr ki tareef ki gayi hai."]
    # Other languages are read as they were typed.
    other = make(["bukhari:2"], llm=FakeLlm(route=decision))
    await other.ask("صبر کیا ہے؟")
    assert other.llm.given("generate")[0]["question"] == "صبر کیا ہے؟"


async def test_a_roman_urdu_answer_is_spelled_by_code(make):
    llm = FakeLlm(generate=draft("مسلمان کی تحقیر نہ کرو اور بغض نہ رکھو۔", "bukhari:2"))
    reply = await make(["bukhari:2"], llm=llm).ask("Bughz ke baare mein hadith")
    assert reply.answer[0].text == "Musalman ki tehqeer na karo aur bughz na rakho."
    assert llm.given("verify")[0]["statements"][0]["text"].startswith("مسلمان")  # it is checked in Urdu


async def test_a_word_of_another_language_does_not_cost_the_sentence(make):
    slip = draft("صبر کرو، 구멍 گھبراؤ۔", "bukhari:2")
    own = OwnWords(words=[OwnWord(word="구멍", own="مت")])
    llm = FakeLlm(generate=slip, own_words=own)
    reply = await make(["bukhari:2"], llm=llm).ask("صبر پر حدیث")
    assert reply.answer[0].text == "صبر کرو، مت گھبراؤ۔" and "repair" not in llm.tasks()
    assert llm.given("own_words")[0]["statements"][0]["words"] == ["구멍"]
    # Without a word for it, or with another slip, the whole statement is written again.
    for answer in (ProviderUnavailableError(), OwnWords(words=[OwnWord(word="구멍", own="don't")])):
        llm = FakeLlm(generate=slip, own_words=answer, repair=Repairs.model_validate({"statements": [{"statement": 1, "text": "صبر کی تعریف کی گئی ہے۔", "hadith_ids": ["bukhari:2"]}]}))
        reply = await make(["bukhari:2"], llm=llm).ask("صبر پر حدیث")
        assert [s.text for s in reply.answer] == ["صبر کی تعریف کی گئی ہے۔"]


async def test_an_urdu_word_with_hindi_letters_needs_no_model(make):
    llm = FakeLlm(generate=draft("जो सبر کرے اسے مصيबت میں اجر ہے۔", "bukhari:2"))
    h = make(["bukhari:2"], llm=llm)
    h.llm.store.vocabulary._counts["ur"] |= {"جو": 9, "سبر": 9, "مصیبت": 9}
    reply = await h.ask("صبر پر حدیث")
    assert reply.answer[0].text == "جو سبر کرے اسے مصیبت میں اجر ہے۔" and "own_words" not in llm.tasks()


async def test_a_statement_that_goes_on_with_he_stays_with_the_one_before(make):
    rows = ["A man was always cheated.", "He went to the Prophet ﷺ.", "The Prophet ﷺ gave him advice."]
    told = Draft.model_validate({"statements": [{"text": t, "hadith_ids": ["bukhari:2"]} for t in rows]})
    reply = await make(llm=FakeLlm(explain=told)).ask("explain bukhari 2")
    assert [s.text for s in reply.answer] == [f"{rows[0]} {rows[1]}", rows[2]]


@pytest.mark.parametrize("text, goes_on", [
    ("جب وہ مڑے تو کھڑے ہوئے۔", True), ("پھر انہوں نے آیت پڑھی۔", True), ("وہ گئے۔", True), ("फिर उन्होंने कहा।", True),
    ("Then he recited a verse.", True), ("نبی ﷺ نے فرمایا۔", False), ("جب کوئی چیز خریدو۔", False),
    ("Heaven is promised.", False), ("When somebody buys, he may return it.", False),
])  # fmt: skip
def test_which_statements_go_on_from_the_one_before(text, goes_on):
    assert bool(_GOES_ON.match(text)) is goes_on


async def test_a_statement_does_not_end_with_a_comma(make):
    for question, text, shown in (
        ("صبر پر حدیث", "صبر کی تعریف کی گئی ہے،", "صبر کی تعریف کی گئی ہے۔"),
        ("patience", "Being steadfast is praised,", "Being steadfast is praised."),
    ):
        reply = await make(["bukhari:2"], llm=FakeLlm(generate=draft(text, "bukhari:2"))).ask(question)
        assert reply.answer[0].text == shown


async def test_a_long_explanation_is_checked_in_few_parts(make):
    rows = [{"text": f"Part {n} of the story is told here.", "hadith_ids": ["bukhari:2"]} for n in range(1, 20)]
    llm = FakeLlm(explain=Draft.model_validate({"statements": rows}))
    reply = await make(llm=llm).ask("explain bukhari 2")
    assert len(reply.answer) == 6 and len(llm.given("verify")) == 2
    assert " ".join(s.text for s in reply.answer) == " ".join(row["text"] for row in rows)


async def test_the_router_gets_words_of_the_hadiths_for_roman_urdu_only(make):
    h = make(["bukhari:2"], ["bukhari:2"])
    h.llm.store.vocabulary.possible_words = lambda question: {"sabr": ["صبر"]}
    await h.ask("Sabr par hadith batao")
    await h.ask("patience")
    assert [d.get("possible_words") for d in h.llm.given("route")] == [{"sabr": ["صبر"]}, None]


async def test_queries_are_searched_in_their_own_script(make):
    decision = RouteDecision(
        route="hadith_topic", query_en="a", query_ur="पेट صبر taste", topic_ur="صبر类", topic_en="patience",
        asked_ar="الصبر сabr", asked_en="What is patience?", asked_ur="सبر",
    )
    h = make(["bukhari:2"], llm=FakeLlm(route=decision))
    await h.ask("patience")
    queries = h.retriever.calls[0][0]
    assert queries.ur == "صبر"
    assert queries.sides() == [[("patience", "en")], [("الصبر", "ar"), ("What is patience?", "en")]]


async def test_weak_evidence_is_stated_in_the_answer(make):
    reply = await make(["abudawud:2"]).ask("patience")
    assert "weak" in reply.answer[-1].text and any("weak" in n for n in reply.notices)
    # A strong hadith that was found but not cited does not hide the weakness.
    weak_only = FakeLlm(generate=draft("Being steadfast is praised.", "abudawud:2"))
    mixed = await make(["abudawud:2", "bukhari:2"], llm=weak_only).ask("patience")
    assert len(mixed.hadiths + mixed.more_hadiths) == 2 and "weak" in mixed.answer[-1].text
    strong = await make(["bukhari:2"]).ask("patience")
    assert len(strong.answer) == 1


async def test_maqtu_and_disputed_notices(make):
    reply = await make(["abudawud:5", "abudawud:3"]).ask("patience")
    notices = {x.hadith_id: " ".join(x.notices) for x in reply.hadiths}
    assert "Successor" in notices["abudawud:5"] and "disagree" in notices["abudawud:3"]
    assert reply.hadiths[0].grades[0].scholar == "Al-Albani"


# --- memory ------------------------------------------------------------------------------


def test_fresh_turn_covers_every_per_turn_field():
    fields = set(typing.get_type_hints(ChatState))
    assert set(fresh_turn()) == fields - {"messages"}


async def test_second_question_starts_clean(make):
    h = make(["bukhari:1"], ["bukhari:3"], ["bukhari:7"], ["bukhari:2"], llm=FakeLlm(grade_documents=graded("irrelevant")))
    assert (await h.ask("vaccines")).status == "not_found"
    assert (await h.state())["rewrite_count"] == 2
    h.llm.overrides.clear()
    reply = await h.ask("patience")
    state = await h.state()
    assert reply.status == "answered" and [x.hadith_id for x in reply.hadiths] == ["bukhari:2"]
    assert state["rewrite_count"] == 0 and state["rejected_ids"] == [] and len(state["queries"]) == 1


async def test_follow_up_explains_the_shown_hadith(make):
    h = make()
    await h.ask("Bukhari 1 dikhao")
    reply = await h.ask("is ki wazahat karo")
    assert [x.hadith_id for x in reply.hadiths] == ["bukhari:1"] and reply.answer
    assert h.llm.tasks() == ["explain", "verify"] and h.retriever.calls == []
    # The writer and the checker are told that "it" is the supplied hadith.
    assert all(h.llm.given(task)[0]["asked_to_explain"] for task in ("explain", "verify"))
    topic = make(["bukhari:2"])
    await topic.ask("patience")
    assert not any(data.get("asked_to_explain") for _, data in topic.llm.calls)


@pytest.mark.parametrize("text, particular", [
    ("is ki wazahat karo", False), ("Aur is mein sawab kya hai?", True), ("What reward does it promise?", True),
])
async def test_a_particular_question_about_a_shown_hadith_is_marked(make, text, particular):
    llm = FakeLlm(contextualize=ContextualizedQuestion(standalone_question=text, hadith_positions=[1]))
    h = make(llm=llm)
    await h.ask("Bukhari 1 dikhao")
    await h.ask(text)
    assert [d["particular_question"] for t, d in h.llm.calls if t in ("generate", "explain", "verify")] == [particular] * 2


async def test_the_model_knows_a_wish_for_an_explanation_that_code_does_not(make):
    llm = FakeLlm(contextualize=ContextualizedQuestion(
        standalone_question="x", hadith_positions=[1], asks_for="explanation"))  # fmt: skip
    h = make(llm=llm)
    await h.ask("Bukhari 1 dikhao")
    await h.ask("is ko bachon wali zuban me btla")
    assert h.llm.tasks()[-3:] == ["contextualize", "explain", "verify"]


async def test_the_stored_grade_answers_a_question_about_authenticity(make):
    llm = FakeLlm(contextualize=ContextualizedQuestion(standalone_question="Is it weak?", hadith_positions=[1]))
    h = make(llm=llm)
    await h.ask("Bukhari 1 dikhao")
    reply = await h.ask("Is it weak?")
    assert reply.answer == [] and reply.hadiths[0].authenticity_label and h.llm.tasks() == ["contextualize"]


async def test_second_one_resolves_by_position(make):
    h = make()
    await h.ask("Muslim 2564")
    reply = await h.ask("doosri wali dikhao")
    assert [x.citation for x in reply.hadiths] == ["Sahih Muslim 2564b"] and reply.answer == []
    assert h.llm.calls == []  # code has counted, no model


async def test_unresolvable_follow_up_asks(make):
    llm = FakeLlm(contextualize=ContextualizedQuestion(standalone_question="", needs_clarification=True))
    h = make(llm=llm)
    await h.ask("Bukhari 1")
    reply = await h.ask("aur woh?")
    assert reply.status == "needs_clarification" and reply.answer[0].text and h.retriever.calls == []


async def test_a_garbled_question_back_is_replaced_by_the_fixed_one(make):
    llm = FakeLlm(contextualize=ContextualizedQuestion(
        standalone_question="", needs_clarification=True, clarifying_question="Aap ki मुराद kya hai?"
    ))  # fmt: skip
    h = make(llm=llm)
    await h.ask("Bukhari 1")
    assert (await h.ask("aur woh?")).answer[0].text.startswith("Aap ki murad kaunsi")


async def test_state_holds_ids_not_hadith_text(make):
    h = make(["bukhari:2"])
    await h.ask("patience")
    assert "first stroke" not in repr(await h.state())


# --- service -----------------------------------------------------------------------------


async def test_stream_sends_tokens_only_after_verification(make):
    order = []
    llm = FakeLlm(verify=lambda d: order.append("verify") or verdict("right"))
    h = make(["bukhari:2"], llm=llm)
    async for name, data in await h.chat.stream("t", "patience"):
        order.append(name)
        json.loads(sse_event(name, data).split("data: ")[1])
    # The hadiths can be read at once, the model's words only after they have been checked.
    assert order.index("hadiths") < order.index("verify") < order.index("token")
    assert [n for n in order if n not in {"status", "token", "verify"}] == ["hadiths", "hadiths", "notices", "done"]


async def test_nobody_waits_for_text_that_is_finished(make):
    text = "The Prophet spoke of patience. " * 80
    h = make(["bukhari:2"], llm=FakeLlm(generate=draft(text.strip(), "bukhari:2")))
    times = [time.monotonic() async for name, _ in await h.chat.stream("t", "patience") if name in ("token", "done")]
    assert len(times) >= 400 and times[-1] - times[0] < 0.5


async def test_hadiths_of_the_extra_searches_reach_the_writer(make):
    grades_only = FakeLlm(choose_hadiths=ProviderUnavailableError())
    h = make(["bukhari:2", "bukhari:3", "bukhari:7", "abudawud:2"], llm=grades_only, max_evidence=2)
    search = h.retriever.search

    async def with_other_sides(queries, filters):
        return replace(await search(queries, filters), other_ids=("abudawud:2",))

    h.retriever.search = with_other_sides
    await h.ask("patience")
    given = [x["id"] for x in dict(h.llm.calls)["generate"]["hadiths"]]
    assert given == ["bukhari:2", "abudawud:2"]


async def test_stream_never_reveals_a_rejected_draft(make):
    h = make(["bukhari:2"], llm=FakeLlm(generate=draft("UNVERIFIED claim", "bukhari:2"), verify=verdict("not_stated")))
    events = [event async for event in await h.chat.stream("t", "patience")]
    assert "UNVERIFIED" not in repr(events) and "token" not in [name for name, _ in events]


async def test_stream_errors_are_generic(make):
    h = make(["bukhari:2"], llm=FakeLlm(generate=RuntimeError("internal secret")))
    events = [event async for event in await h.chat.stream("t", "patience")]
    assert events[-1][0] == "error" and "secret" not in repr(events)


async def test_busy_conversation_is_409_but_others_run(make):
    gate = asyncio.Event()
    h = make(["bukhari:2"], ["bukhari:2"], ["bukhari:2"])
    original = h.retriever.search

    async def slow(*args):
        await gate.wait()
        return await original(*args)
    h.retriever.search = slow
    first = asyncio.create_task(h.ask("patience", "one"))
    await asyncio.sleep(0.05)
    with pytest.raises(AppError) as busy:
        await h.ask("again", "one")
    with pytest.raises(AppError):
        await h.chat.stream("one", "again")
    assert busy.value.status == 409
    other = asyncio.create_task(h.ask("patience", "two"))
    gate.set()
    assert (await first).status == (await other).status == "answered"
    assert (await h.ask("Bukhari 1", "one")).status == "answered"


async def test_disconnect_stops_work_and_frees_the_conversation(make):
    h = make(["bukhari:2"])

    async def never(*_):
        await asyncio.Event().wait()
    h.retriever.search = never
    events = await h.chat.stream("t", "patience")
    await anext(events)
    await events.aclose()
    async with asyncio.timeout(5):  # cancelling takes a moment on a busy computer
        while h.chat._busy:
            await asyncio.sleep(0.01)
    assert (await h.ask("Bukhari 1")).status == "answered"


async def test_history_and_delete(make):
    h = make(["bukhari:2"])
    await h.ask("patience")
    history = await h.chat.history("t")
    assert [item.role for item in history] == ["user", "assistant"]
    assert history[1].answer.hadiths[0].text_en.startswith("Patience")
    await h.chat.delete("t")
    assert await h.chat.history("t") == []


def test_prompt_evidence_has_no_grades(store):
    assert set(for_prompt(store.get_many(["abudawud:3"]))[0]) == {"id", "english"}


def test_a_cut_translation_is_shown_with_a_note_but_not_given_to_the_model(store):
    whole, only_english = store.get_many(["bukhari:2", "bukhari:4"])
    cut = replace(whole, cut_translation=True)
    assert set(for_prompt([cut])[0]) == {"id", "urdu", "arabic"}
    shown = HadithOut.from_hadith(cut)
    assert shown.text_en == whole.text_en and "breaks off" in " ".join(shown.notices)
    assert not any("breaks off" in n for n in HadithOut.from_hadith(whole).notices)
    # Without another language, a cut text is still better than none.
    assert set(for_prompt([replace(only_english, cut_translation=True)])[0]) == {"id", "english"}
