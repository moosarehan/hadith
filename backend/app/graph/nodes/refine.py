"""Choose the hadiths to show and to explain. Whole hadiths only: just ids go in or out."""

import asyncio
import logging

from app.errors import AppError
from app.graph.evidence import ANSWERS, FEW, numbered, refine_evidence, word_count
from app.graph.state import ChatState, GraphDeps, asked
from app.llm.schemas import BestHadiths
from app.notices import rests_only_on_weak
from app.retrieval.fusion import group_near_duplicates

logger = logging.getLogger(__name__)
LONGEST_CHOICE = 12.0  # seconds; if every model refuses, the grades have to do
COMPARED = 16  # whole hadiths in one request


async def _best(state: ChatState, deps: GraphDeps) -> list[str]:
    """The hadiths that answer the question best, or nothing if there is no need or no way to compare them.

    They were graded in several requests that did not know of each other, by a small model that takes a
    supplication of the prayer for one before sleep. So a better one reads those that are left side by side.
    """
    kept = set(state["kept_ids"])
    grade_of: dict[str, str] = {}
    for grade in ANSWERS:
        if len(grade_of) < FEW:  # with enough direct answers, a hadith that has another subject is not needed
            graded = [r["hadith_id"] for r in state["document_grades"] if r["grade"] == grade]
            grade_of |= dict.fromkeys((i for i in graded if i in kept), grade)
    if len(grade_of) <= FEW:
        return []
    found = await asyncio.to_thread(deps.store.get_many, list(grade_of))
    # Of two that say the same the first one is taken, and that should not be a weak one.
    found.sort(key=lambda h: (ANSWERS.index(grade_of[h.hadith_id]), rests_only_on_weak([h])))
    found = found[:COMPARED]
    try:
        async with asyncio.timeout(LONGEST_CHOICE):
            result = await deps.llm.structured(
                "choose_hadiths", {"question": asked(state), "hadiths": numbered(found)}, BestHadiths
            )
    except (AppError, TimeoutError):
        logger.warning("the found hadiths could not be compared; using their grades")
        return []
    numbers = [n for n in dict.fromkeys(result.best + result.also) if n not in result.repeats]
    return [found[n - 1].hadith_id for n in numbers if 0 < n <= len(found)]


def _choose(state: ChatState, deps: GraphDeps, best: list[str]) -> list[str]:
    grades = [(i, "direct") for i in best] or [
        (row["hadith_id"], row["grade"])
        for row in state["document_grades"]
        if row["hadith_id"] in state["kept_ids"]
    ]
    ids = [hadith_id for hadith_id, _ in grades]
    hadiths = deps.store.get_many(ids)
    counts = {h.hadith_id: word_count(h) for h in hadiths}
    groups = group_near_duplicates(
        deps.store.comparison_texts(ids), deps.settings.near_duplicate_threshold
    )
    return refine_evidence(
        grades,
        groups,
        counts,
        deps.settings.max_evidence,
        deps.settings.evidence_word_budget,
        set() if best else set(state["other_ids"]),
        {h.hadith_id for h in hadiths if rests_only_on_weak([h])},
    )


async def refine(state: ChatState, deps: GraphDeps) -> dict:
    notices = state["notices"]
    if not state["topic_named"]:
        notices = [*notices, "related_only"]
    elif state["retrieval_state"] != "correct":
        notices = [*notices, "partial_evidence"]
    best = await _best(state, deps)
    chosen = await asyncio.to_thread(_choose, state, deps, best)
    more = [i for i in state["kept_ids"] if i not in chosen]
    return {"evidence_ids": chosen, "more_ids": more, "notices": notices}
