"""Scores one LLM candidate on the fixed test set. Everything here is checked by code."""

import asyncio
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel

from app.db.hadith_store import HadithStore
from app.errors import AppError
from app.graph.evidence import ANSWERS, for_prompt, numbered
from app.language import LANGUAGE_NAMES, detect_language, written_language
from app.llm.provider import LlmClient, StructuredOutputError
from app.llm.schemas import DocumentGrades, Draft, RouteDecision
from app.llm.selection import ModelScore

WEIGHTS = {"routing": 25, "grading": 25, "grounded": 25, "language": 15, "structured": 10}
RUNS = 2


@dataclass
class Tally:
    passed: dict[str, list[bool]] = field(default_factory=lambda: {name: [] for name in WEIGHTS})
    latencies: list[float] = field(default_factory=list)
    calls: int = 0
    failures: int = 0
    invented: bool = False
    samples: dict[str, str] = field(default_factory=dict)

    def rate(self, check: str) -> float:
        results = self.passed[check]
        return sum(results) / len(results) if results else 0.0

    def score(self, model: str) -> ModelScore:
        return ModelScore(
            model=model,
            total=round(sum(weight * self.rate(name) for name, weight in WEIGHTS.items()), 2),
            median_latency=statistics.median(self.latencies) if self.latencies else float("inf"),
            failure_rate=self.failures / self.calls if self.calls else 1.0,
            invented_citation=self.invented,
        )


class CandidateRun:
    def __init__(self, llm: LlmClient, model: str, store: HadithStore, parallel: int = 6) -> None:
        self._llm = llm
        self._model = model
        self._store = store
        self._slots = asyncio.Semaphore(parallel)
        self.tally = Tally()

    async def run(self, cases: Sequence[dict]) -> Tally:
        await asyncio.gather(*(self._case(case) for _ in range(RUNS) for case in cases))
        return self.tally

    async def _ask(self, task: str, data: dict, schema: type[BaseModel]) -> BaseModel | None:
        self.tally.calls += 1
        async with self._slots:
            try:
                done = await self._llm.complete(self._model, task, data, schema)
            except AppError as exc:
                self.tally.failures += 1
                if isinstance(exc, StructuredOutputError):
                    self.tally.passed["structured"].append(False)
                return None
        self.tally.latencies.append(done.seconds)
        self.tally.passed["structured"].append(done.first_try)
        return done.value

    async def _case(self, case: dict) -> None:
        jobs = [self._routing(case)]
        if case.get("relevant"):
            jobs += [self._grading(case), self._answer(case)]
        await asyncio.gather(*jobs)

    async def _routing(self, case: dict) -> None:
        result = await self._ask("route", {"question": case["question"]}, RouteDecision)
        self.tally.passed["routing"].append(
            isinstance(result, RouteDecision) and result.route == case["route"]
        )

    async def _grading(self, case: dict) -> None:
        hadiths = self._store.get_many(case["relevant"] + case["unrelated"])
        data = {"question": case["question"], "hadiths": numbered(hadiths)}
        result = await self._ask("grade_documents", data, DocumentGrades)
        given = {g.hadith: g.grade for g in result.grades} if isinstance(result, DocumentGrades) else {}
        for number, hadith in enumerate(hadiths, start=1):
            expected = ANSWERS if hadith.hadith_id in case["relevant"] else ("irrelevant",)
            self.tally.passed["grading"].append(given.get(number) in expected)

    async def _answer(self, case: dict) -> None:
        supplied = (case["relevant"] if case["answerable"] else []) + case["unrelated"]
        language = written_language(case["lang"])
        data = {
            "question": case["question"],
            "answer_language": LANGUAGE_NAMES[language],
            "is_fatwa_question": case["route"] == "fatwa",
            "hadiths": for_prompt(self._store.get_many(supplied)),
        }
        result = await self._ask("generate", data, Draft)
        if not isinstance(result, Draft):
            self.tally.passed["grounded"].append(False)
            return
        cited = {i for statement in result.statements for i in statement.hadith_ids}
        if cited - set(supplied):
            self.tally.invented = True
        if not case["answerable"]:
            self.tally.passed["grounded"].append(not result.statements)
            return
        self.tally.passed["grounded"].append(bool(cited) and cited <= set(case["relevant"]))
        text = " ".join(statement.text for statement in result.statements)
        self.tally.passed["language"].append(bool(text) and detect_language(text) == language)
        self.tally.samples.setdefault(case["question"], text)
