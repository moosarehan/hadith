import json

from langchain_core.messages import AIMessage

from app.llm.comparison import CandidateRun
from app.llm.nvidia import ProviderFailure, RateLimiter
from app.llm.provider import LlmClient
from app.llm.selection import ModelChoice
from tests.conftest import ROOT

CASE = {"id": "m1", "lang": "roman_ur", "question": "Sabr par hadith batao", "route": "hadith_topic",
        "relevant": ["bukhari:2"], "unrelated": ["bukhari:7"], "answerable": True}


class Scripted:
    def __init__(self, cited="bukhari:2", broken=False):
        self.cited, self.broken = cited, broken

    async def complete(self, model, messages, task, options):
        if self.broken:
            raise ProviderFailure(400)
        name = options["response_format"]["json_schema"]["name"]
        replies = {
            "RouteDecision": {"route": "hadith_topic"},
            "DocumentGrades": {"sufficient": True, "asked_about": "patience", "mentioned_in": [], "grades": [
                {"hadith": 1, "grade": "relevant"}, {"hadith": 2, "grade": "irrelevant"}]},
            # Roman Urdu answers are written in Urdu script first.
            "Draft": {"statements": [{"text": "صبر کی اہمیت بتائی گئی ہے", "hadith_ids": [self.cited]}]},
        }
        return AIMessage(json.dumps(replies[name]))


async def run(store, transport):
    llm = LlmClient(transport, RateLimiter(1000), ModelChoice("", ""))
    tally = await CandidateRun(llm, "m", store).run([CASE])
    return tally.score("m")


async def test_perfect_model_scores_100(store):
    score = await run(store, Scripted())
    assert score.total == 100 and not score.disqualified


async def test_invented_citation_disqualifies(store):
    assert (await run(store, Scripted(cited="bukhari:999"))).disqualified


async def test_failing_model_is_disqualified(store):
    assert (await run(store, Scripted(broken=True))).failure_rate == 1.0


def test_evaluation_files_have_the_required_mix():
    def rows(name):
        return [json.loads(x) for x in (ROOT / "eval" / name).read_text(encoding="utf-8").splitlines()]
    cases = [row["lang"] for row in rows("model_selection.jsonl")]
    assert {lang: cases.count(lang) for lang in set(cases)} == {"ur": 15, "roman_ur": 15, "hi": 5, "en": 5}
    questions = rows("questions.jsonl")
    assert len(questions) == 60 and sum(bool(q.get("no_answer")) for q in questions) == 10
    assert {q["route"] for q in questions} == {"exact_lookup", "hadith_topic", "fatwa", "general"}
