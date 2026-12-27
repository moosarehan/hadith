"""Whole-hadith refinement. No LLM call, and only ids go in or out."""

import asyncio

from app.graph.evidence import refine_evidence, word_count
from app.graph.state import ChatState, GraphDeps
from app.notices import rests_only_on_weak
from app.retrieval.fusion import group_near_duplicates


def _choose(state: ChatState, deps: GraphDeps) -> list[str]:
    grades = [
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
        set(state["other_ids"]),
        {h.hadith_id for h in hadiths if rests_only_on_weak([h])},
    )


async def refine(state: ChatState, deps: GraphDeps) -> dict:
    notices = state["notices"]
    if not state["topic_named"]:
        notices = [*notices, "related_only"]
    elif state["retrieval_state"] != "correct":
        notices = [*notices, "partial_evidence"]
    chosen = await asyncio.to_thread(_choose, state, deps)
    more = [i for i in state["kept_ids"] if i not in chosen]
    return {"evidence_ids": chosen, "more_ids": more, "notices": notices}
