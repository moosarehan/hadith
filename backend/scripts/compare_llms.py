"""Compare two LLM candidates on our own task, pick the winner and save the choice."""

import asyncio
import json
import sys
from datetime import UTC, datetime

import _bootstrap  # noqa: F401

from app.config import ROOT, Settings, get_settings
from app.db.hadith_store import HadithStore
from app.errors import AppError
from app.llm.comparison import WEIGHTS, CandidateRun, Tally
from app.llm.nvidia import RateLimiter
from app.llm.provider import LlmClient, NvidiaChat
from app.llm.schemas import RouteDecision
from app.llm.selection import ModelChoice, ModelScore, NoUsableModelError, select_model

CASES = ROOT / "eval" / "model_selection.jsonl"
REPORT = ROOT / "eval" / "model_selection.md"


async def is_available(llm: LlmClient, model: str) -> bool:
    """One cheap call. It also finds the output method this model supports."""
    try:
        await llm.complete(model, "route", {"question": "Sabr par hadith"}, RouteDecision)
    except AppError as exc:
        print(f"unavailable: {model} ({type(exc).__name__})")
        return False
    print(f"available:   {model}")
    return True


async def pick_candidates(settings: Settings, llm: LlmClient) -> list[str]:
    models = [*settings.llm_candidates[:2], settings.llm_reserve_model]
    found = await asyncio.gather(*(is_available(llm, model) for model in models))
    usable = [model for model, ok in zip(models, found, strict=True) if ok]
    if settings.llm_reserve_model in usable[:2]:
        print(f"NOTE: a candidate is unavailable, so the reserve {settings.llm_reserve_model} is used")
    return usable[:2]


def report(winner: str, scores: list[ModelScore], tallies: list[Tally]) -> str:
    lines = ["# LLM selection", "", f"Date: {datetime.now(UTC).date()}", "", f"**Winner: `{winner}`**", ""]
    lines += ["| Check | Weight | " + " | ".join(f"`{s.model}`" for s in scores) + " |"]
    lines += ["|---|---|" + "---|" * len(scores)]
    for name, weight in WEIGHTS.items():
        lines.append(f"| {name} | {weight} | " + " | ".join(f"{t.rate(name):.0%}" for t in tallies) + " |")
    for title, values in (
        ("Total", [f"{s.total:.1f}" for s in scores]),
        ("Median latency (s)", [f"{s.median_latency:.1f}" for s in scores]),
        ("Failed calls", [f"{s.failure_rate:.0%}" for s in scores]),
        ("Disqualified", [str(s.disqualified) for s in scores]),
    ):
        lines.append(f"| {title} | | " + " | ".join(values) + " |")
    lines += ["", "Code cannot judge how natural the Urdu sounds. Please read the samples.", ""]
    for score, tally in zip(scores, tallies, strict=True):
        lines += [f"## Samples: `{score.model}`", ""]
        for question, text in list(tally.samples.items())[:5]:
            lines += [f"**{question}**", "", text, ""]
    return "\n".join(lines)


async def main() -> int:
    settings = get_settings()
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line]
    limiter = RateLimiter(settings.nvidia_requests_per_minute)
    chat = NvidiaChat(settings.nvidia_base_url, settings.nvidia_api_key)
    llm = LlmClient(chat, limiter, ModelChoice("", ""))
    models = await pick_candidates(settings, llm)
    if len(models) < 2:
        print("Two working models are needed. Nothing was selected or written.")
        return 1
    store = HadithStore(settings.hadith_db)
    runs = [CandidateRun(llm, model, store) for model in models]
    tallies = list(await asyncio.gather(*(run.run(cases) for run in runs)))
    scores = [tally.score(model) for tally, model in zip(tallies, models, strict=True)]
    store.close()
    try:
        winner, fallback = select_model(*scores, tie_default=settings.llm_candidates[0])
    except NoUsableModelError as exc:
        REPORT.write_text(report("none", scores, tallies), encoding="utf-8")
        print(f"{exc}. See {REPORT}")
        return 1
    result = {
        "winner": winner,
        "fallback": fallback,
        "methods": llm.methods,
        "date": datetime.now(UTC).isoformat(),
        "scores": [
            {"model": s.model, "total": s.total, "median_latency": s.median_latency,
             "failure_rate": s.failure_rate, "invented_citation": s.invented_citation,
             "checks": {name: t.rate(name) for name in WEIGHTS}}
            for s, t in zip(scores, tallies, strict=True)
        ],
    }
    settings.model_selection_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    REPORT.write_text(report(winner, scores, tallies), encoding="utf-8")
    print(f"winner: {winner}, fallback: {fallback}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
