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
from app.corpus.citations import parse_references
from app.errors import AppError, ProviderUnavailableError
from app.graph.evidence import for_prompt, gives_reason, refine_evidence
from app.graph import compare as comparing
from app.graph.graph import build_graph
from app.graph.intent import asks_for_one_thing, wants_explanation, wants_text_only
from app.graph.nodes import generate as writing
from app.graph.nodes import route as routing
from app.graph.nodes.generate import _DAUGHTER, _GOES_ON, NO_REASON
from app.graph.nodes.grade_documents import decide
from app.graph.nodes.verify import check_statement
from app.graph.service import ChatService
from app.graph.state import ChatState, GraphDeps, fresh_turn
from app.llm.schemas import (
    BestHadiths, ContextualizedQuestion, DocumentGrades, Draft, Explanation, GeneralAnswer, KnownHadith, LongExplanation,
    OwnWord, OwnWords, Recall, RecalledHadith, Repairs,
    Objections, PointedAnswer, RewrittenQueries, RouteDecision, VerificationResult,
)
from app.retrieval.fusion import group_near_duplicates
from app.retrieval.hybrid import RetrievalResult
from tests.conftest import LONG_TEXT, ROOT


class FakeRetriever:
    store = None

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    async def search(self, queries, filters):
        self.calls.append((queries, filters))
        ids = self.results.pop(0) if self.results else []
        return RetrievalResult([i for i in ids if i not in filters.excluded_ids], True)

    def same_reports(self, hadith_ids):
        return group_near_duplicates(self.store.comparison_texts(hadith_ids), 0.2)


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
        self.recalls = []  # these run next to the router, so they are kept out of the order of the calls

    async def structured(self, task, data, schema):
        if task in ("grade_documents", "choose_hadiths"):
            assert not any("id" in row for row in data["hadiths"])  # these see short numbers
            data = {k: self._with_ids(v) if isinstance(v, list) else v for k, v in data.items()}
        (self.recalls if task.startswith("recall") else self.calls).append((task, data))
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

    def recall(self, data):
        return Recall()

    recall_again = recall

    def general_answer(self, data):
        return GeneralAnswer(answer="Hello there", needs_retrieval=False)

    def grade_documents(self, data):
        return graded("relevant", True)(data)

    def choose_hadiths(self, data):
        return BestHadiths(best=[row["hadith"] for row in data["hadiths"]])

    def judge_objections(self, data):
        return Objections(objections=[])

    def own_words(self, data):
        return OwnWords(words=[])

    def rewrite_query(self, data):
        n = len(data["earlier_queries"])
        return RewrittenQueries(query_en=f"new {n}", query_ur="صدمے")

    def generate(self, data):
        return draft(PRAISED[data["answer_language"]], *(row["id"] for row in data["hadiths"]))

    explain = translate = generate

    def explain_long(self, data):
        numbers = range(1, data["most_steps"])
        steps = [{"scenes": f"{n}", "hadith_id": data["hadiths"][0]["id"], "text": f"Step {n} is told."} for n in numbers]
        return LongExplanation.model_validate({"opening": "Step 0 is told.", "steps": steps[::-1]})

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
        llm.store = retriever.store = store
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
    decision = RouteDecision(route="hadith_topic", query_en="a", query_ur="ب")
    h = make(["bukhari:2"], llm=FakeLlm(route=decision, recall=known("abc"), recall_again=known("dbe", asks="What is b?")))
    await h.ask("patience")
    queries = h.retriever.calls[0][0]
    # Both models take turns, and what both of them know is searched once.
    assert queries.more == tuple((f"الصبر {'ابتثج'['abcde'.index(e)]}", e) for e in "adbce")
    assert queries.meaning == "What is b?"  # the router gave none


async def test_a_slow_or_broken_recall_does_not_stop_the_search(make, monkeypatch):
    async def slow(*_):
        await asyncio.sleep(5)

    monkeypatch.setattr(routing, "RECALL_WAIT", 0.05)
    h = make(["bukhari:2"], llm=FakeLlm(recall_again=ProviderUnavailableError()))
    ask = h.llm.structured
    monkeypatch.setattr(h.llm, "structured", lambda task, *rest: slow() if task == "recall" else ask(task, *rest))
    reply = await asyncio.wait_for(h.ask("patience"), 4)
    assert reply.status == "answered" and h.retriever.calls[0][0].more == ()


async def test_a_named_hadith_needs_no_recall(make):
    h = make()
    await h.ask("Explain Bukhari 2")
    assert h.llm.recalls == []


async def test_one_failed_part_of_the_grading_does_not_lose_the_others(make):
    def flaky(data):
        if data["hadiths"][0]["id"] == "bukhari:1":
            raise ProviderUnavailableError
        return graded("direct", True)(data)

    h = make(SIX, llm=FakeLlm(grade_documents=flaky), grading_batch=2)
    reply = await h.ask("patience")
    shown = {x.hadith_id for x in reply.hadiths + reply.more_hadiths}
    assert reply.status == "answered" and shown <= set(SIX[2:]) and shown
    assert not {"bukhari:1", "bukhari:2"} & set((await h.state())["rejected_ids"])  # nobody has read them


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


def known(letters, asks=""):
    rows = [RecalledHadith(arabic=f"الصبر {'ابتثج'['abcde'.index(e)]} xyz", english=e) for e in letters]
    return Recall(asks=asks, hadiths=rows)


SIX = ["bukhari:1", "bukhari:2", "bukhari:3", "bukhari:7", "abudawud:1", "abudawud:2"]


async def test_all_direct_hadiths_are_read_side_by_side_before_some_are_shown(make):
    llm = FakeLlm(grade_documents=graded("direct", True), choose_hadiths=BestHadiths(best=[3, 99, 3, 4], also=[2], repeats=[{"hadith": 4, "same_as": 3}]))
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


async def test_other_sides_are_compared_although_there_are_direct_answers(make):
    async def shown(direct, best):
        given = {i: "relevant" for i in SIX} | dict.fromkeys(direct, "direct")
        llm = FakeLlm(grade_documents=grades(True, **given), choose_hadiths=BestHadiths(best=best))
        reply = await make(SIX, llm=llm).ask("patience")
        return [row["id"] for row in llm.given("choose_hadiths")[0]["hadiths"]], [x.hadith_id for x in reply.hadiths]

    direct = SIX[:4]
    given, chosen = await shown(direct, [2, 1])
    # The small model calls many a well-known hadith only relevant, so the better one reads those too.
    assert set(given[:4]) == set(direct) and set(given) == set(SIX) and chosen == [given[1], given[0]]
    given, chosen = await shown(direct[:2], [3, 2])
    assert set(given[:2]) == set(direct[:2]) and len(given) == 6 and chosen == [given[2], given[1]]


async def test_a_long_story_is_explained_in_steps(make, monkeypatch):
    h = make()
    monkeypatch.setattr(writing, "LONG", 3)
    monkeypatch.setattr(writing, "VERY_LONG", 10_000)
    reply = await h.ask("explain bukhari 2")
    assert [s.text for s in reply.answer] == [f"Step {n} is told." for n in range(writing.MOST_PARTS)]
    assert "explain" not in h.llm.tasks()
    # The writer gets the whole hadith, however long it is.
    whole = h.llm.store.get_many(["bukhari:2"])[0]
    assert h.llm.given("explain_long")[0]["hadiths"][0]["english"] == whole.text_en
    monkeypatch.setattr(writing, "VERY_LONG", 3)
    assert len((await make().ask("explain bukhari 2")).answer) == writing.MOST_STEPS


async def test_a_long_story_in_the_wrong_language_is_written_again(make, monkeypatch):
    monkeypatch.setattr(writing, "LONG", 3)
    def story(text):
        return LongExplanation.model_validate({
            "opening": text, "steps": [{"scenes": "1", "hadith_id": "bukhari:2", "text": text}]
        })  # fmt: skip

    drafts = [story("He told them all about the revelation."), story("انہوں نے وحی کا حال بتایا۔")]
    h = make(llm=FakeLlm(explain_long=drafts))
    await h.ask("بخاری 2 سمجھائیں")
    first, second = h.llm.given("explain_long")[:2]
    assert "feedback" not in first
    assert "Urdu" in second["feedback"]


def long_story(chapters, told, scenes=10, **more):
    return LongExplanation.model_validate({
        "scenes": [f"{n}. Scene {n}." for n in range(1, scenes + 1)], "chapters": chapters, "opening": "It is about him.",
        "steps": [
            {"scenes": chapters[n - 1].split(":")[0], "hadith_id": "bukhari:2", "text": f"Part {n} is told."} for n in told
        ], **more,
    })  # fmt: skip


async def test_a_chapter_that_was_forgotten_is_told_by_itself(make, monkeypatch):
    monkeypatch.setattr(writing, "LONG", 3)
    chapters = ["1-3: He came.", "4-6: He was healed.", "7-10: He refused."]
    told = Repairs.model_validate({"statements": [{"statement": 6, "text": "The man became well.", "hadith_ids": ["bukhari:2"]}]})
    h = make(llm=FakeLlm(explain_long=long_story(chapters, (1, 3)), repair=told))
    reply = await h.ask("explain bukhari 2")
    assert [s.text for s in reply.answer] == [
        "It is about him.", "Part 1 is told.", "The man became well.", "Part 3 is told.",
    ]  # fmt: skip
    (asked,) = h.llm.given("repair")
    assert [(s["statement"], s["text"]) for s in asked["statements"]] == [(6, "He was healed.")]
    # A story of which every chapter is told needs no second request.
    h = make(llm=FakeLlm(explain_long=long_story(chapters, (1, 2, 3))))
    await h.ask("explain bukhari 2")
    assert h.llm.tasks().count("explain_long") == 1
    assert "repair" not in h.llm.tasks()


async def test_a_step_of_a_story_is_repaired_twice(make, monkeypatch):
    monkeypatch.setattr(writing, "LONG", 3)
    def better(text):
        return Repairs.model_validate({"statements": [{"statement": 3, "text": text, "hadith_ids": ["bukhari:2"]}]})

    story = long_story(["1-5: He came.", "6-10: He left."], (1, 2))
    failed = verdict("right", "right", "changed")
    checks = [failed, failed, verdict("right", "right", "right")]
    h = make(llm=FakeLlm(explain_long=story, verify=checks, repair=[better("The man went out."), better("The man left.")]))
    reply = await h.ask("explain bukhari 2")
    assert [s.text for s in reply.answer] == ["It is about him.", "Part 1 is told.", "The man left."]
    first, second = h.llm.given("repair")
    assert "tried before" in second["statements"][0]["problem"]
    assert "tried before" not in first["statements"][0]["problem"]
    # What still fails then is left out, and the user is told so.
    h = make(llm=FakeLlm(explain_long=story, verify=failed, repair=better("The man went out.")))
    reply = await h.ask("explain bukhari 2")
    assert len(reply.answer) == 2
    assert len(h.llm.given("repair")) == 2


def test_scenes_after_the_last_chapter_become_one_more():
    assert writing._chapters(long_story(["1-3: He came.", "4–6: He left."], (1, 2), scenes=8)) == {
        3: "He came.", 6: "He left.", 8: "7. Scene 7. 8. Scene 8.",
    }  # fmt: skip
    assert writing._chapters(long_story(["1: He came.", "2-7: He left."], (1, 2), scenes=8)) == {1: "He came.", 7: "He left."}


def test_a_miscounted_last_chapter_stays_the_last_one():
    story = long_story(["1-2: He came.", "3: Allah was pleased with the blind man."], (1, 2), scenes=3)
    story.scenes += ["4. The bald man refused.", "5. The angel said that Allah was pleased with the blind man."]
    assert writing._chapters(story) == {
        2: "He came.", 4: "4. The bald man refused.", 5: "Allah was pleased with the blind man.",
    }  # fmt: skip
    assert [step.scenes for step in story.steps] == ["1-2", "5"]


async def test_a_story_with_too_few_scenes_is_written_again(make, monkeypatch):
    monkeypatch.setattr(writing, "LONG", 3)
    monkeypatch.setattr(writing, "WORDS_OF_A_SCENE", 2)
    h = make(llm=FakeLlm(explain_long=[long_story(["1: He came."], (1,), scenes=1), long_story(["1-10: He came."], (1,))]))
    await h.ask("explain bukhari 2")
    assert "too short" in h.llm.given("explain_long")[1]["feedback"]


async def test_a_hard_word_of_a_story_is_explained(make, monkeypatch):
    monkeypatch.setattr(writing, "LONG", 3)
    words = [{"word": "part", "meaning": "one piece of the whole story"}]
    h = make(llm=FakeLlm(explain_long=long_story(["1-10: He came."], (1,), hard_words=words)))
    reply = await h.ask("explain bukhari 2")
    assert reply.answer[1].text == 'Part 1 is told. "Part" means one piece of the whole story.'


def test_a_meaning_that_the_check_rejects_is_left_out():
    text = "اس کے بہت سے حقوق ہیں۔ حقوق کا مطلب ہے واجب رقم۔ وہ چلا گیا۔"
    row = {"text": text, "problem": "It explains حقوق as money."}
    assert writing._without_meaning(row, "ur") == "اس کے بہت سے حقوق ہیں۔ وہ چلا گیا۔"
    assert writing._without_meaning(row | {"problem": "He did not leave."}, "ur") == text


def test_a_story_does_not_become_one_paragraph():
    parts = [{"text": text, "hadith_ids": ["bukhari:1"]} for text in ("A man came. " * 10, "He sat. " * 10, "He left. " * 20)]
    assert [s["text"][:7] for s in writing._joined(parts)] == ["A man c", "He left"]


def test_a_long_statement_becomes_several_paragraphs():
    text = " ".join(f"The man saw thing number {n} on his way through the dark night." for n in range(12))
    parts = writing._paragraphs([{"text": "It is about him.", "hadith_ids": ["bukhari:1"]}, {"text": text, "hadith_ids": ["bukhari:1"]}])
    assert len(parts) == 4
    assert all(len(s["text"]) <= writing.LONG_PART and s["hadith_ids"] == ["bukhari:1"] for s in parts)
    assert " ".join(s["text"] for s in parts[1:]) == text


def test_words_of_respect_get_no_meaning():
    draft = explained("عائشہ رضی اللہ عنہا نے یہ بتایا۔", words={"رضی اللہ عنہا": "اللہ ان سے خوش ہو"})
    assert with_meanings(draft, "ur", lambda word: 0)[0]["text"] == "عائشہ رضی اللہ عنہا نے یہ بتایا۔"


def test_two_persons_of_a_story_who_do_the_same_are_both_told():
    text = "The angel came to the {} in his old shape and asked him for a camel, but he said that he owned nothing at all."
    parts = [{"text": text.format(who), "hadith_ids": ["bukhari:1"]} for who in ("leper", "gardener", "gardener")]
    assert len(writing._without_repeats(parts)) == 1
    assert [s["text"] for s in writing._without_repeats(parts, 1)] == [text.format("leper"), text.format("gardener")]


def test_a_step_with_an_unknown_id_belongs_to_the_long_hadith(store):
    story = LongExplanation.model_validate({
        "opening": "opening", "steps": [{"hadith_id": "bukhari:4", "scenes": "1-3", "text": "told"}]
    })  # fmt: skip
    assert writing._in_order(story, store.get_many(["bukhari:1"]))[1]["hadith_ids"] == ["bukhari:1"]


def test_the_steps_of_a_story_stand_in_the_order_of_the_hadith(store):
    short, long = store.get_many(["bukhari:2"])[0], replace(store.get_many(["bukhari:1"])[0], text_en=LONG_TEXT)
    steps = [("bukhari:1", 9), ("bukhari:2", 0), ("bukhari:1", 0), ("bukhari:1", 2)]
    story = LongExplanation.model_validate({
        "opening": "opening", "steps": [{"hadith_id": i, "scenes": f"{n}", "text": f"{i} {n}"} for i, n in steps]
    })  # fmt: skip
    told = writing._in_order(story, [short, long])
    assert [s["text"] for s in told] == ["opening", "bukhari:1 2", "bukhari:1 9", "bukhari:2 0"]
    assert [s["hadith_ids"] for s in told] == [["bukhari:1"]] * 3 + [["bukhari:2"]]


def test_the_first_step_does_not_repeat_the_opening(store):
    hadiths = [replace(store.get_many(["bukhari:1"])[0], text_en=LONG_TEXT)]
    first, second = "لوگوں نے عائشہ رضی اللہ عنہا کے خلاف جھوٹی کہانی بنائی۔", "وہ بیمار ہو گئیں۔"
    story = LongExplanation.model_validate({
        "opening": "لوگوں نے عائشہ رضی اللہ عنہا کے خلاف جھوٹی باتیں پھیلائیں اور اللہ نے ان کی براءت بتائی۔",
        "steps": [{"hadith_id": "bukhari:1", "scenes": f"{n}", "text": t} for n, t in ((1, first), (4, second))],
    })  # fmt: skip
    assert [s["text"] for s in writing._in_order(story, hadiths)] == [story.opening, second]


@pytest.mark.parametrize(("text", "language", "wrong"), [
    ("اللہ پر وحی نازل ہوئی اور آپ نے اعلان کیا۔", "ur", True),
    ("اللہ تعالیٰ پر یہ آیت نازل ہوئی۔", "ur", True),
    ("अल्लाह पर वह्य नाज़िल हुई।", "hi", True),
    ("The revelation came to Allah.", "en", True),
    ("رسول اللہ ﷺ پر وحی نازل ہوئی۔", "ur", False),
    ("رسول اللہ صلی اللہ علیہ وسلم پر وحی نازل ہوئی۔", "ur", False),
    ("رسول اللہ پر وحی نازل ہوئی۔", "ur", False),
    ("जब रसूल अल्लाह पर वही नाज़िल होती।", "hi", False),
    ("وہ اللہ پر ایمان لائے۔", "ur", False),
    ("The revelation came to Allah's Messenger.", "en", False),
    ("The revelation came to the Prophet ﷺ from Allah.", "en", False),
])  # fmt: skip
def test_a_revelation_never_comes_to_allah(store, text, language, wrong):
    found = check_statement(text, ["bukhari:1"], store.get_many(["bukhari:1"]), language)
    assert any("revelation" in problem for problem in found) is wrong


@pytest.mark.parametrize(("text", "language", "wrong"), [
    ("یہ غیبت ہے چاہے وہ بات اس میں موجود ہو یا نہ ہو۔", "ur", True),
    ("یہ غیبت ہے، بات سچ ہو یا نہ ہو۔", "ur", True),
    ("यह ग़ीबत है चाहे वह बात सच हो या न हो।", "hi", True),
    ("It is backbiting whether it is true or not.", "en", True),
    ("اگر وہ بات اس میں ہو تو غیبت ہے، اگر نہ ہو تو بہتان۔", "ur", False),
    ("جو چاہے روزہ رکھے۔", "ur", False),
])  # fmt: skip
def test_two_cases_are_not_thrown_together(store, text, language, wrong):
    hadith = replace(store.get_many(["bukhari:1"])[0], text_en="If it is in him, it is one thing.", text_ur="اگر")
    assert any("two cases" in p for p in check_statement(text, ["bukhari:1"], [hadith], language)) is wrong
    either = replace(hadith, text_en="It is so, whether he likes it or not.")
    assert not any("two cases" in p for p in check_statement(text, ["bukhari:1"], [either], language))


def explained(*texts, words):
    return Explanation.model_validate({
        "statements": [{"text": t, "hadith_ids": ["bukhari:1"]} for t in texts],
        "hard_words": [{"word": w, "meaning": m} for w, m in words.items()],
    })  # fmt: skip


def with_meanings(draft, language, count):
    statements = [{"text": s.text, "hadith_ids": s.hadith_ids} for s in draft.statements]
    return writing._with_meanings(statements, draft.hard_words, language, count)


def test_a_hard_word_is_explained_where_it_first_comes():
    count = {"گناہ": 688}.get
    known = lambda word: count(word, 0)  # noqa: E731
    draft = explained(
        "وہ یتیم کی کفالت کرتا ہے", "کفالت بڑا کام ہے، گناہ نہیں۔",
        words={"کفالت": "بچے کی دیکھ بھال کرنا", "گناہ": "برا کام", "بہتان": "جھوٹا الزام"},
    )  # fmt: skip
    assert [s["text"] for s in with_meanings(draft, "ur", known)] == [
        "وہ یتیم کی کفالت کرتا ہے۔ کفالت کا مطلب ہے بچے کی دیکھ بھال کرنا۔",
        "کفالت بڑا کام ہے، گناہ نہیں۔",  # everybody knows this one, and the third word is in no sentence
    ]
    # A meaning that uses the word itself, or another script, explains nothing.
    bad = explained("He slandered him.", words={"slandered": "to say slandered things", "him": "وہ"})
    assert with_meanings(bad, "en", lambda word: 0)[0]["text"] == "He slandered him."
    twice = explained("ایک دغاباز آیا۔", "یہ دغابازی ہے۔", words={"دغاباز": "دھوکا دینے والا", "دغابازی": "دھوکا دینا"})
    assert with_meanings(twice, "ur", known)[1]["text"] == "یہ دغابازی ہے۔"
    told = explained("غیبت ایسی بات کہنا ہے جو اسے بری لگے۔", words={"غیبت": "ایسی بات کہنا جو اسے بری لگے"})
    assert with_meanings(told, "ur", known)[0]["text"] == "غیبت ایسی بات کہنا ہے جو اسے بری لگے۔"
    good = explained("This is Slander.", words={"slander": "to say false things about somebody"})
    text = with_meanings(good, "en", lambda word: 0)[0]["text"]
    assert text == 'This is Slander. "Slander" means to say false things about somebody.'


async def test_a_word_explained_by_itself_is_written_again(make):
    first = explained("ہر دغاباز کا جھنڈا ہوگا۔", words={"دغاباز": "جو کسی کے ساتھ دغا کرے"})
    second = explained("ہر دھوکا دینے والے کا جھنڈا ہوگا۔", words={})
    for draft in (first, second):
        draft.statements[0].hadith_ids = ["bukhari:2"]
    llm = FakeLlm(explain=[first, second])
    reply = await make(llm=llm).ask("بخاری 2 سمجھائیں")
    assert reply.answer[0].text == "ہر دھوکا دینے والے کا جھنڈا ہوگا۔"
    assert "دغاباز" in llm.given("explain")[1]["feedback"]
    assert not writing._still_hard(explained("یہ کفالت ہے۔", words={"کفالت": "بچے کی دیکھ بھال کرنا"}))


async def test_an_explanation_with_meanings_reaches_the_user(make):
    draft = explained("یہ کفالت ہے۔", words={"کفالت": "دیکھ بھال کرنا"})
    draft.statements[0].hadith_ids = ["bukhari:2"]
    reply = await make(llm=FakeLlm(explain=draft)).ask("بخاری 2 سمجھائیں")
    assert reply.answer[0].text == "یہ کفالت ہے۔ کفالت کا مطلب ہے دیکھ بھال کرنا۔"


def test_the_models_are_told_what_two_fingers_mean(store):
    plain = store.get_many(["bukhari:1"])[0]
    shown = replace(plain, text_ar="أَنَا وَكَافِلُ الْيَتِيمِ فِي الْجَنَّةِ كَهَاتَيْنِ وَأَشَارَ بِأُصْبُعَيْهِ السَّبَّابَةَ وَالْوُسْطَى")
    first, second = for_prompt([plain, shown])
    assert "gesture" not in first
    assert "very close" in second["gesture"]
    assert second["arabic"] == shown.text_ar  # the hadith itself stays as it is


def test_two_fingers_are_no_sisters(store):
    plain = store.get_many(["bukhari:1"])[0]
    shown = replace(plain, text_ar="أَخَوَيْنِ كَهَاتَيْنِ أُخْتَانِ وَأَلْصَقَ إِصْبَعَيْهِ السَّبَّابَةَ وَالْوُسْطَى")
    wrong = "وہ جنت میں بھائی ہوں گے جیسے دو بہنیں ہوں۔"
    assert any("fingers" in p for p in check_statement(wrong, ["bukhari:1"], [shown], "ur"))
    assert check_statement("وہ جنت میں بہت قریب ہوں گے۔", ["bukhari:1"], [shown], "ur") == []
    assert check_statement(wrong, ["bukhari:1"], [plain], "ur") == []


def test_a_bracket_at_the_end_is_not_part_of_the_statement():
    assert [writing._ended(t, "ur") for t in ("انہوں نے کہا کہ نہیں۔'}, {", "وہ آئے،", "وہ آئے۔")] == [
        "انہوں نے کہا کہ نہیں۔", "وہ آئے۔", "وہ آئے۔",
    ]  # fmt: skip


def test_references_at_the_end_are_cut_off(store):
    hadiths = store.get_many(["bukhari:1", "bukhari:2"])
    for end in ("، حدیث کے حوالے: [بخاری:1, بخاری:2]. ", " (بخاری 2)۔", " [bukhari:1]"):
        assert writing._without_references("وعدہ توڑنا بری عادت ہے" + end, hadiths) == "وعدہ توڑنا بری عادت ہے"
    for text in (
        "وعدہ توڑنا بری عادت ہے۔ [بخاری:99]",  # not supplied: the check has to see it
        "He fasted (three days).",
        "انہوں نے کہا: وعدہ پورا کرو (ہمیشہ)۔",
    ):
        assert writing._without_references(text, hadiths) == text


def test_the_same_saying_comes_with_its_other_translations(store):
    hadith = store.get_many(["bukhari:2"])[0]
    prompt = for_prompt([hadith], {"bukhari:2": ["Another translation."]})[0]
    assert prompt["elsewhere"] == ["Another translation."] and "elsewhere" not in for_prompt([hadith])[0]


def test_a_condition_comes_with_a_hint(store):
    """The writer told "had I not heard it, I would not have given it" as if he had not given it."""
    hadith = store.get_many(["bukhari:2"])[0]
    asked = replace(hadith, text_ar="لَوْلاَ أَنْ أَشُقَّ عَلَى أُمَّتِي لأَمَرْتُهُمْ", text_en="Were it not hard, I would order it.")
    assert "what really happened" in for_prompt([asked])[0]["if_not"]
    why = replace(asked, text_en="Why do they not come?")  # the same word in a question
    assert "if_not" not in for_prompt([hadith])[0] and "if_not" not in for_prompt([why])[0]


def test_a_daughter_is_not_called_a_son():
    texts = ["زینب بن جحش", "ام حبیبہ بن ابی سفیان", "عبداللہ بن عمر", "امام بن ماجہ"]
    assert [_DAUGHTER.sub(r"\1 بنت", t) for t in texts] == ["زینب بنت جحش", "ام حبیبہ بنت ابی سفیان", *texts[2:]]


async def test_only_hadiths_that_answer_the_question_stand_behind_show_more(make):
    given = dict.fromkeys(SIX, "relevant") | dict.fromkeys(SIX[:4], "direct")
    best = BestHadiths(best=[1, 2], repeats=[{"hadith": 3, "same_as": 1}], other_subject=[4])
    reply = await make(SIX, llm=FakeLlm(grade_documents=grades(True, **given), choose_hadiths=best)).ask("patience")
    assert len(reply.hadiths) == 2 and len(reply.more_hadiths) == 1
    assert {x.hadith_id for x in reply.hadiths + reply.more_hadiths} < set(SIX[:4])


async def test_a_named_hadith_does_not_wait_for_the_router(make, monkeypatch):
    async def slow(*_):
        await asyncio.sleep(5)

    h = make(["bukhari:1"])
    monkeypatch.setattr(routing, "NAMED_WAIT", 0.05)
    ask = h.llm.structured
    monkeypatch.setattr(h.llm, "structured", lambda task, *rest: slow() if task == "route" else ask(task, *rest))
    reply = await asyncio.wait_for(h.ask("Bukhari 2 and its place in the life of a trader"), 3)
    assert reply.route == "exact_lookup" and [x.hadith_id for x in reply.hadiths] == ["bukhari:2"] and reply.answer


@pytest.mark.parametrize("text, wanted", [
    ("Tirmidhi 3180 expain kru buht easy words mai", True), ("explian Bukhari 1", True), ("Bukhari 1 samjhoa", True),
    ("Bukhari 1 on trade", False), ("Does Bukhari 1 mention prayer?", False),
])  # fmt: skip
def test_a_mistyped_wish_is_understood(text, wanted):
    assert wants_explanation(parse_references(text).remainder) is wanted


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


def judged(verdict_):
    return Objections.model_validate({"objections": [{"statement": 2, "verdict": verdict_}]})


@pytest.mark.parametrize("judge, texts, asked_for", [
    (judged("false_objection"), ["Being steadfast is praised.", "Allah helps who tries."], 1),
    (judged("true_objection"), ["Being steadfast is praised."], 1),
    (Objections(objections=[]), ["Being steadfast is praised."], 1),
    (ProviderUnavailableError(), ["Being steadfast is praised."], comparing.TRIES),
    ([ProviderUnavailableError(), judged("false_objection")], ["Being steadfast is praised.", "Allah helps who tries."], 2),
])
async def test_a_right_statement_is_not_lost_by_a_false_objection(make, monkeypatch, judge, texts, asked_for):
    monkeypatch.setattr(comparing, "NEXT_TRY", 0)
    better = Repairs.model_validate({"statements": [
        {"statement": 2, "text": "Allah helps who tries.", "hadith_ids": ["bukhari:3"]},
    ]})
    checks = [verdict("right", "changed"), verdict("right", "changed")]
    llm = FakeLlm(generate=TWO, repair=better, verify=checks, judge_objections=judge)
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [s.text for s in reply.answer] == texts
    assert llm.tasks().count("judge_objections") == asked_for  # only when nothing can be written again
    asked = llm.given("judge_objections")[0]["statements"]
    assert [(s["statement"], s["text"], s["objection"]) for s in asked] == [
        (2, "Allah helps who tries.", "The hadith says it differently: fix it.")
    ]
    assert any("left out" in n for n in reply.notices) == (len(texts) == 1)


def by_hadith(**verdicts):
    """The verdict on a statement depends on the hadith that it is laid beside."""
    def check(data):
        rows = [
            {"statement": s["statement"], "helps": True, "verdict": (v := verdicts.get(s["cites"][0].replace(":", "_"), "right")),
             "correction": "" if v == "right" else "This hadith speaks of an oath, not of testimony."}
            for s in data["statements"]
        ]
        return VerificationResult.model_validate({"checks": rows})
    return check


BOTH = draft("False testimony is a great sin.", "bukhari:2", "bukhari:3")


async def test_a_note_about_two_hadiths_is_laid_beside_each_of_them(make):
    """What only one of them says once passed for the other one too."""
    own = Repairs.model_validate({"statements": [{"statement": 2, "text": "A false oath is a great sin.", "hadith_ids": ["bukhari:3"]}]})
    llm = FakeLlm(generate=BOTH, repair=own, verify=[by_hadith(bukhari_3="changed"), by_hadith()])
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [s["cites"] for s in llm.given("verify")[0]["statements"]] == [["bukhari:2"], ["bukhari:3"]]
    assert [(s.text, s.citations) for s in reply.answer] == [
        ("False testimony is a great sin.", ["bukhari:2"]), ("A false oath is a great sin.", ["bukhari:3"])
    ]
    problem = llm.given("repair")[0]["statements"]
    assert len(problem) == 1 and "speaks of an oath" in problem[0]["problem"] and "note of its own" in problem[0]["problem"]


@pytest.mark.parametrize("repair", [Repairs(statements=[]), None])
async def test_a_note_never_stands_beside_a_hadith_that_does_not_say_it(make, repair):
    llm = FakeLlm(generate=BOTH, verify=by_hadith(bukhari_3="changed"), judge_objections=judged("true_objection"))
    if repair:
        llm.overrides["repair"] = repair
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [(s.text, s.citations) for s in reply.answer] == [("False testimony is a great sin.", ["bukhari:2"])]
    assert not any("left out" in n for n in reply.notices)  # the reader still has the statement


async def test_a_note_that_fits_all_its_hadiths_stays_one(make):
    llm = FakeLlm(generate=BOTH)
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [(s.text, s.citations) for s in reply.answer] == [("False testimony is a great sin.", ["bukhari:2", "bukhari:3"])]
    assert "repair" not in llm.tasks()


async def test_the_writer_looks_again_before_it_says_that_there_is_no_reason(make):
    shown = [{"text": "Allah gives him patience because he is patient.", "hadith_ids": ["bukhari:3"]}]
    denies = PointedAnswer(told=False, not_told="It does not say why.", statements=shown)
    llm = FakeLlm(
        contextualize=ContextualizedQuestion(standalone_question="why?", hadith_positions=[1]),
        generate=[Draft(statements=shown), denies, PointedAnswer(told=True, statements=shown)],
    )
    h = make(["bukhari:3"], llm=llm)
    await h.ask("patience")
    reply = await h.ask("why does Allah make him patient?")
    assert [s.text for s in reply.answer] == [shown[0]["text"]]
    first, second = llm.given("generate")[-2:]
    assert first["reasons"][0].startswith("Whoever remains patient") and "that deed is why" in second["feedback"]


@pytest.mark.parametrize("text, once", [
    ("وہ غصے کا گھونٹ نگلتا ہے ہے۔", "وہ غصے کا گھونٹ نگلتا ہے۔"), ("وہ بار بار آیا۔", "وہ بار بار آیا۔"),
    ("वह सब्र करता है है।", "वह सब्र करता है।"), ("He said the the truth.", "He said the truth."), ("Theirs is a sin.", "Theirs is a sin."),
])
def test_a_little_word_said_twice_stands_once(text, once):
    assert writing._ended(text, "en") == once


@pytest.mark.parametrize("language, texts, again", [
    ("ur", ["صبر تو صدمے کے شروع میں ہے۔"], True),
    ("ur", ["صبر صدمے کے شروع میں ہے۔", "صبر تو صدمے کے شروع میں۔"], True),
    ("ur", ["جب کوئی مشکل آئے تو فوراً برداشت کرو۔", "بعد میں خود ہی دل ٹھہر جاتا ہے۔"], False),
    ("en", ["Patience is at the first stroke.", "It is at the stroke of a calamity."], True),
    ("en", ["When something bad happens, stay calm at once.", "Later everybody becomes calm anyway."], False),
    ("hi", ["सब्र पहले सदमे पर है।"], True), ("hi", ["सब्र पहले सदमे पर है।", "उसी वक़्त सह लेना असली सब्र है।"], False),
])
def test_an_explanation_that_only_repeats_is_noticed(store, language, texts, again):
    told = Explanation.model_validate({"statements": [{"text": t, "hadith_ids": ["bukhari:2"]} for t in texts], "hard_words": []})
    assert bool(writing._only_told_again(told, store.get_many(["bukhari:2"]), language, store)) is again


def with_picture(meaning, *statements):
    return Explanation.model_validate({
        "pictures": [{"hadith_id": "bukhari:2", "picture": "the first stroke", "stands_for": "at once", "in_easy_words": meaning}],
        "statements": [{"text": t, "hadith_ids": ["bukhari:2"]} for t in statements], "hard_words": [],
    })  # fmt: skip


async def test_the_meaning_of_a_figure_of_speech_is_part_of_the_explanation(make):
    """The writer knew it, but left it out, and the checker took it for an addition of the writer."""
    llm = FakeLlm(explain=with_picture("Whoever stays calm at once is steadfast.", "He spoke of patience."))
    reply = await make(llm=llm).ask("explain bukhari 2")
    assert [s.text for s in reply.answer] == ["He spoke of patience.", "Whoever stays calm at once is steadfast."]
    assert llm.tasks().count("explain") == 1  # nothing is missing, so it is not asked again
    checked = llm.given("verify")[0]["statements"]
    assert all(s["pictures"] == ["the first stroke = at once"] for s in checked)


def test_a_meaning_that_the_statements_tell_already_is_not_repeated():
    told = with_picture("Stay calm at once.", "He said that you should stay calm at once.")
    statements = [s.model_dump() for s in told.statements]
    assert len(writing._with_pictures(statements, told.pictures, ["bukhari:2"])) == 1
    assert writing._with_pictures(statements, told.pictures, ["bukhari:3"])[0]["text"] == statements[0]["text"]


@pytest.mark.parametrize("hadith_has, stopped", [("sneezing", True), ("no word for it", False), ("nothing", False), ("north", True)])
def test_a_word_is_a_slip_only_if_the_hadith_has_another_one(hadith_has, stopped):
    word = {"word": "\u06a9\u06be\u0627\u0646\u0633\u06cc", "english": "cough", "hadith_has": hadith_has, "fits": False}
    check = VerificationResult.model_validate({"checks": [{"statement": 1, "verdict": "right", "new_words": [word]}]}).checks[0]
    assert bool(comparing._problem(check)) is stopped


async def test_nobody_overrules_what_code_has_found(make):
    copied = draft(" ".join(LONG_TEXT.split()[:22]), "bukhari:4")
    again = Repairs.model_validate({"statements": [copied.statements[0].model_dump() | {"statement": 1}]})
    llm = FakeLlm(generate=copied, repair=again, verify=verdict("changed"), judge_objections=judged("false_objection"))
    assert (await make(["bukhari:4"], llm=llm).ask("patience")).status == "evidence_only"
    assert "judge_objections" not in llm.tasks()


async def test_a_hadith_beside_the_question_goes_to_the_others(make):
    llm = FakeLlm(generate=TWO, verify=verdict("right", "right", strays=[2]))
    reply = await make(["bukhari:2", "bukhari:3"], llm=llm).ask("patience")
    assert [h.hadith_id for h in reply.hadiths] == ["bukhari:2"]
    assert [h.hadith_id for h in reply.more_hadiths] == ["bukhari:3"]


@pytest.mark.parametrize("text, one_thing", [
    ("Pehli hadith mein do logon par jaiz kyun kaha gaya? Asaan alfaz mein samjhao", True),
    ("پہلی حدیث میں ایسا کیوں کہا گیا؟ آسان الفاظ میں سمجھائیں", True),
    ("दूसरी हदीस में ऐसा क्यों कहा गया, आसान अल्फाज़ में समझाओ", True),
    ("Why does the second one say this? Explain it simply", True), ("who said this?", True),
    ("explain the hadith about the man who gave water when he was thirsty", False),
    ("teesri hadith asaan alfaz mein samjhao", False), ("is ka matlab kya hai", False),
])
async def test_why_wants_an_answer_and_not_only_an_explanation(make, text, one_thing):
    assert asks_for_one_thing(text) is one_thing
    points = ContextualizedQuestion(standalone_question=text, hadith_positions=[1], asks_for="explanation")
    h = make(["bukhari:2", "bukhari:3"], llm=FakeLlm(contextualize=points))
    await h.ask("patience")
    await h.ask(text)
    assert h.llm.given("verify")[-1]["particular_question"] is one_thing


@pytest.mark.parametrize("language, said", [("en", NO_REASON["en"]), ("ur", NO_REASON["ur"]), ("roman_ur", "Hadith mein us ki wajah")])
@pytest.mark.parametrize("told", [True, False])
async def test_code_says_that_a_hadith_states_no_reason(make, monkeypatch, language, said, told):
    monkeypatch.setattr(writing, "reasons", lambda hadith: [])
    text = {"en": "Why does the first one say this?", "ur": "پہلی حدیث میں ایسا کیوں کہا گیا؟"}.get(language, "Pehli hadith mein aisa kyun kaha gaya?")
    shown = {"text": PRAISED["English" if language == "en" else "Urdu in Urdu script"], "hadith_ids": ["bukhari:2"]}
    llm = FakeLlm(
        contextualize=ContextualizedQuestion(standalone_question=text, hadith_positions=[1]),
        generate=lambda data: PointedAnswer(told=told, not_told="" if told else "The model says it too.", statements=[shown])
        if data["particular_question"] else Draft(statements=[shown]),
    )
    h = make(["bukhari:2", "bukhari:3"], llm=llm)
    await h.ask({"en": "patience", "ur": "صبر کیا ہے؟"}.get(language, "sabr kya hai"))
    reply = await h.ask(text)
    assert reply.answer[0].text.startswith(said) and len(reply.answer) == 2
    assert said not in str(llm.given("verify")[-1])  # what code knows needs no check


@pytest.mark.parametrize("text, repeats", [
    ("حدیث میں یہ نہیں بتایا گیا کہ حسد ان دو لوگوں کے بارے میں جائز کیوں ہے۔", True),
    ("The hadith does not say why envy is allowed for these two.", True), ("हदीस में यह नहीं बताया गया कि ऐसा क्यों है।", True),
    ("اس کی وجہ نہیں بتائی گئی، بلکہ صرف یہ کہ ہر شخص کو نیت کا اجر ملے گا۔", False),
    ("The Prophet ﷺ did not say who will win.", False), ("صبر وہی ہے جو صدمے کے شروع میں ہو۔", False),
])
def test_a_missing_reason_is_said_once(text, repeats):
    assert writing._only_denies(text) is repeats


async def test_the_writer_says_what_else_a_hadith_does_not_tell(make):
    pointed = PointedAnswer(told=False, not_told="It does not say who asked.", statements=[{"text": PRAISED["English"], "hadith_ids": ["bukhari:2"]}])
    llm = FakeLlm(
        contextualize=ContextualizedQuestion(standalone_question="who asked?", hadith_positions=[1]),
        generate=[Draft(statements=pointed.statements), pointed],
    )
    h = make(["bukhari:2", "bukhari:3"], llm=llm)
    await h.ask("patience")
    reply = await h.ask("who asked?")
    assert [s.text for s in reply.answer] == ["It does not say who asked.", PRAISED["English"]]
    assert "reasons" not in llm.given("generate")[-1]


@pytest.mark.parametrize("arabic, english, reason", [
    ("لا حسد إلا في اثنتين", "Envy is allowed for two", False), ("فإنه لا يدري", None, True),
    ("ليس الشديد بالصرعة إنما الشديد الذي يملك نفسه", None, True), ("إنما الصبر عند الصدمة الأولى", None, False),
    (None, "Do it, for he does not know", True), (None, "He prayed for his son", False),
    (None, "Whoever visits the sick, angels pray for him", True), (None, "Two men: a man whom Allah gave wealth", False), (None, "because of that", True),
    ("لاَ يَدْخُلُ الْجَنَّةَ مَنْ لاَ يَأْمَنُ جَارُهُ", None, True), ("خَرَجَ مِنَ الْبَيْتِ وَمَنَعَهُ", None, False),
    (None, "He will not enter Paradise whose neighbour is not safe from him", True),
])
def test_a_reason_needs_a_word_that_joins_it(store, arabic, english, reason):
    hadith = replace(store.get_many(["bukhari:2"])[0], text_ar=arabic, text_en=english)
    assert gives_reason(hadith) is reason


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


async def test_an_arabic_word_that_no_urdu_reader_knows_is_replaced(make):
    own = OwnWords(words=[OwnWord(word="متحاب", own="محبت کرنے والے")])
    llm = FakeLlm(generate=draft("دو متحاب لوگوں کے لیے صبر اجر ہے۔", "bukhari:2"), own_words=own)
    reply = await make(["bukhari:2"], llm=llm).ask("صبر پر حدیث")
    assert reply.answer[0].text == "دو محبت کرنے والے لوگوں کے لیے صبر اجر ہے۔"
    assert llm.given("own_words")[0]["statements"][0]["words"] == ["متحاب"]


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
