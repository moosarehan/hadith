"""Recall@10 and MRR for each search setup, full answers with --answers, the checker with --checker."""

import argparse
import asyncio
import json
import statistics
import sys
import time
from collections import Counter

import _bootstrap  # noqa: F401
import httpx
from langgraph.checkpoint.memory import InMemorySaver

from app.config import ROOT, get_settings
from app.db.hadith_store import HadithStore
from app.errors import AppError
from app.graph.compare import compare
from app.graph.graph import build_graph
from app.graph.service import ChatService
from app.graph.state import GraphDeps
from app.llm import nvidia
from app.llm.nvidia import NvidiaHttp, RateLimiter
from app.llm.provider import Llm
from app.notices import MESSAGES
from app.retrieval.filters import SearchFilters, SearchQueries
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.hybrid import HybridRetriever
from app.runtime import make_embedder, make_llm, make_reranker, open_vector_search

TOP = 10
PARALLEL = 5
STATEMENTS = 6  # as many as the longest answer has
# The expected hadiths were chosen from these two books only.
JUDGED = ("bukhari", "muslim")


def metrics(ranked: list[str], relevant: list[str]) -> tuple[float, float]:
    top = ranked[:TOP]
    recall = len(set(top) & set(relevant)) / min(len(relevant), TOP)
    first = next((rank for rank, i in enumerate(top, start=1) if i in relevant), None)
    return recall, 1 / first if first else 0.0


async def evaluate_search(retriever: HybridRetriever, questions: list[dict], k: int) -> None:
    results: dict[str, list[tuple[float, float]]] = {}
    found: list[float] = []
    filters = SearchFilters(JUDGED)
    semantic_down = False
    for question in questions:
        texts = question["queries"]
        queries = SearchQueries(texts["en"], texts["ur"], asked=(texts.get("ar") or "",))
        keyword = await retriever.keyword_lists(queries, filters)
        rankings = {"keyword only": keyword}
        semantic = None if semantic_down else await retriever.semantic_lists(queries, filters)
        semantic_down = semantic is None
        if semantic is not None:
            rankings |= {"semantic only": semantic, "hybrid": keyword + semantic}
        for name, lists in rankings.items():
            ranked = [i for i, _ in reciprocal_rank_fusion(lists, k)]
            results.setdefault(name, []).append(metrics(ranked, question["relevant"]))
            if name == "hybrid":
                reranked = await retriever.rerank(queries.en, ranked[:30])
                results.setdefault("hybrid + reranker", []).append(metrics(reranked, question["relevant"]))
        relevant = set(question["relevant"])
        candidates = (await retriever.search(queries, filters)).hadith_ids
        found.append(len(relevant.intersection(candidates)) / len(relevant))
    print(f"{len(questions)} questions\n{'setup':<20}Recall@10   MRR")
    for name in ("keyword only", "semantic only", "hybrid", "hybrid + reranker"):
        rows = results.get(name, [])
        if len(rows) < len(questions):
            print(f"{name:<20}not measured: semantic search is unavailable")
            continue
        print(f"{name:<20}{sum(r for r, _ in rows) / len(rows):.3f}       {sum(m for _, m in rows) / len(rows):.3f}")
    print(f"all that the app hands to the grader: {sum(found) / len(found):.3f} of the expected hadiths are in it")


async def evaluate_answers(chat: ChatService, questions: list[dict]) -> None:
    by_id = {q["id"]: q for q in questions}
    related_only = set(MESSAGES["related_only"].values())
    counts: Counter[str] = Counter()
    seconds: list[float] = []
    slots = asyncio.Semaphore(PARALLEL)

    async def one(question: dict) -> None:
        async with slots:
            started = time.monotonic()
            try:
                if "after" in question:
                    await chat.answer(question["id"], by_id[question["after"]]["question"])
                reply = await chat.answer(question["id"], question["question"])
            except AppError as exc:
                counts["errors"] += 1
                print(f"{question['id']} error {exc.code}", flush=True)
                return
        seconds.append(time.monotonic() - started)
        shown = {hadith.hadith_id for hadith in reply.hadiths}
        counts["route correct"] += reply.route == question["route"]
        counts[f"status {reply.status}"] += 1
        if question.get("no_answer"):
            told = bool(related_only & set(reply.notices))
            counts["no-answer: not found"] += reply.status == "not_found"
            counts["no-answer: told that only related hadiths exist"] += told
        elif related_only & set(reply.notices):
            counts["wrongly called only related"] += 1
        if question["relevant"]:
            counts["with expected hadiths"] += 1
            counts["expected hadith shown"] += bool(shown & set(question["relevant"]))
        print(f"{question['id']} {seconds[-1]:.0f}s {reply.route} {reply.status} {sorted(shown)}", flush=True)

    await asyncio.gather(*map(one, questions))
    print(f"\n{len(questions)} questions, median {statistics.median(seconds or [0]):.0f}s")
    for name, count in sorted(counts.items()):
        print(f"{name}: {count}")


# What the checker is told about the question, here for sentences without one.
EXPLAIN = {
    "question": "What do these hadiths say?", "is_fatwa_question": False, "asked_to_explain": True,
    "particular_question": False, "topic_named": True,
}  # fmt: skip


async def evaluate_checker(llm: Llm, store: HadithStore, pairs: list[dict]) -> None:
    """Every pair has the same sentence once right and once with one slip."""
    counts: Counter[str] = Counter()
    slots = asyncio.Semaphore(2)

    async def answer(rows: list[dict], kind: str) -> None:
        async with slots:
            statements = {n: {"text": r[kind], "hadith_ids": r["hadith_ids"]} for n, r in enumerate(rows, 1)}
            hadiths = store.get_many(list(dict.fromkeys(i for r in rows for i in r["hadith_ids"])))
            checks = await compare(statements, hadiths, EXPLAIN, llm, store.vocabulary)
            found = {n: check.problem for n, check in checks.items() if check.problem}
        for n, row in enumerate(rows, start=1):
            counts[f"{row['set']}: {kind} statements"] += 1
            counts[f"{row['set']}: {kind} statements that were stopped"] += n in found
            if (n in found) != (kind == "wrong"):
                print(f"{'MISSED' if kind == 'wrong' else 'STOPPED'} {row[kind]} | {found.get(n) or row['slip']}")

    jobs = []
    for lang, part in sorted({(row["lang"], row["set"]) for row in pairs}):
        rows = [row for row in pairs if (row["lang"], row["set"]) == (lang, part)]
        for start in range(0, len(rows), STATEMENTS):
            jobs += [answer(rows[start : start + STATEMENTS], kind) for kind in ("right", "wrong")]
    await asyncio.gather(*jobs)
    for name, count in sorted(counts.items()):
        print(f"{name}: {count}")


def read_rows(name: str) -> list[dict]:
    text = (ROOT / "eval" / name).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line]


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", action="store_true", help="run the whole graph")
    parser.add_argument("--baseline", action="store_true", help="no query rewrites or regeneration")
    parser.add_argument(
        "--checker", nargs="*", metavar="SET",
        help="does the checker find wrong words? All pairs of eval/checker.jsonl, or only these sets",
    )  # fmt: skip
    options = parser.parse_args()
    settings = get_settings()
    if options.baseline:
        settings = settings.model_copy(update={"max_rewrites": 0, "max_regenerations": 0})
    questions = read_rows("questions.jsonl")
    store = HadithStore(settings.hadith_db)
    limiter = RateLimiter(settings.nvidia_requests_per_minute)
    if options.checker is not None:
        sys.stdout.reconfigure(encoding="utf-8")
        nvidia.MAX_WAIT_SECONDS = 600  # a refused call is no wrong verdict
        pairs = [r for r in read_rows("checker.jsonl") if r["set"] in (options.checker or [r["set"]])]
        await evaluate_checker(make_llm(settings, limiter), store, pairs)
        store.close()
        return 0
    async with httpx.AsyncClient() as client, open_vector_search(settings) as index:
        http = NvidiaHttp(client, settings.nvidia_api_key.get_secret_value(), limiter)
        retriever = HybridRetriever(
            store, make_embedder(settings, http), index,
            make_reranker(settings, http), settings,
        )
        if options.answers:
            deps = GraphDeps(store, retriever, make_llm(settings, limiter), settings)
            await evaluate_answers(ChatService(build_graph(deps, InMemorySaver()), store), questions)
        else:
            judged = [q for q in questions if q["relevant"] and "queries" in q]
            await evaluate_search(retriever, judged, settings.rrf_k)
    store.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
