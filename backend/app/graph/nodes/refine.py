"""Choose the hadiths to show and to explain. Whole hadiths only: just ids go in or out."""

import asyncio
import logging

from app.db.hadith_store import Hadith
from app.errors import AppError
from app.graph.evidence import ANSWERS, FEW, numbered, refine_evidence, word_count
from app.graph.state import ChatState, GraphDeps, asked
from app.llm.schemas import BestHadiths
from app.notices import rests_only_on_weak, source_rank

logger = logging.getLogger(__name__)
LONGEST_CHOICE = 20.0  # seconds; if every model refuses, the grades have to do
COMPARED = 16  # whole hadiths in one request


async def _best(state: ChatState, deps: GraphDeps) -> tuple[list[str], list[str]]:
    """The hadiths that answer the question best, and those that turned out to have another subject.

    Nothing if there is no need or no way to compare them.

    They were graded in several requests that did not know of each other, by a small model that takes a
    supplication of the prayer for one before sleep. So a better one reads those that are left side by side.
    """
    kept = set(state["kept_ids"])
    grade_of = {
        r["hadith_id"]: r["grade"]
        for r in state["document_grades"] if r["grade"] in ANSWERS and r["hadith_id"] in kept
    }  # fmt: skip
    found = await asyncio.to_thread(_different, list(grade_of), grade_of, deps)
    if len(found) <= FEW:
        return [], []
    try:
        async with asyncio.timeout(LONGEST_CHOICE):
            result = await deps.llm.structured(
                "choose_hadiths", {"question": asked(state), "hadiths": numbered(found)}, BestHadiths
            )
    except (AppError, TimeoutError):
        logger.warning("the found hadiths could not be compared; using their grades")
        return [], []
    id_of = {n: hadith.hadith_id for n, hadith in enumerate(found, start=1)}
    numbers = list(dict.fromkeys(result.best + result.also))
    for repeat in result.repeats:
        if repeat.hadith in numbers and repeat.same_as in numbers and repeat.hadith != repeat.same_as:
            numbers.remove(repeat.hadith)
    return [id_of[n] for n in numbers if n in id_of], [id_of[n] for n in result.other_subject if n in id_of]


def _different(ids: list[str], grade_of: dict[str, str], deps: GraphDeps) -> list[Hadith]:
    """Of every report one hadith, those with a direct answer first.

    Five direct hadiths can be the same report five times. Counted as five, they kept out all other sides of the
    topic, which the small model had only called relevant.
    """
    rank = {i: source_rank(kind) for i, kind in deps.store.authenticity(ids).items()}
    groups = deps.retriever.same_reports(ids)
    grade = {min(group, key=rank.__getitem__): min(ANSWERS.index(grade_of[i]) for i in group) for group in groups}
    taken = sorted(grade, key=grade.__getitem__)[:COMPARED]  # equal ones stay in the order of the search
    # Of two that say the same in other words the model takes the first one: that should have the best source.
    return deps.store.get_many(sorted(taken, key=lambda i: (grade[i], rank[i])))


def _choose(state: ChatState, deps: GraphDeps, best: list[str]) -> list[str]:
    grades = [(i, "direct") for i in best] or [
        (row["hadith_id"], row["grade"])
        for row in state["document_grades"]
        if row["hadith_id"] in state["kept_ids"]
    ]
    ids = [hadith_id for hadith_id, _ in grades]
    hadiths = deps.store.get_many(ids)
    counts = {h.hadith_id: word_count(h) for h in hadiths}
    rank = {h.hadith_id: source_rank(h.authenticity) for h in hadiths}
    groups = [sorted(group, key=rank.__getitem__) for group in deps.retriever.same_reports(ids)]
    return refine_evidence(
        grades,
        groups,
        counts,
        deps.settings.max_evidence,
        deps.settings.evidence_word_budget,
        set() if best else set(state["other_ids"]),
        {h.hadith_id for h in hadiths if rests_only_on_weak([h])},
    )


def _others(state: ChatState, chosen: list[str], best: list[str], strays: list[str]) -> list[str]:
    """What stands behind "show more": only hadiths that answer the question themselves.

    One that only touches it is offered if there is little else and nobody has compared them.
    """
    grade_of = {row["hadith_id"]: row["grade"] for row in state["document_grades"]}
    direct = {i for i in state["kept_ids"] if grade_of.get(i) == "direct"}
    few = len(direct) < FEW and not best
    wanted = direct | set(best) | {i for i in state["kept_ids"] if few and grade_of.get(i) == "relevant"}
    return [i for i in state["kept_ids"] if i in wanted and i not in chosen and i not in strays]


async def refine(state: ChatState, deps: GraphDeps) -> dict:
    notices = state["notices"]
    if not state["topic_named"]:
        notices = [*notices, "related_only"]
    elif state["retrieval_state"] != "correct":
        notices = [*notices, "partial_evidence"]
    best, strays = await _best(state, deps)
    chosen = await asyncio.to_thread(_choose, state, deps, best)
    more = _others(state, chosen, best, strays)
    return {"evidence_ids": chosen, "more_ids": more, "notices": notices}
