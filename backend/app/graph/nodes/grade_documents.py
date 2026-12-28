"""CRAG. The LLM grades relevance; code decides what happens next."""

import asyncio
import logging

from app.db.hadith_store import Hadith
from app.errors import AppError
from app.graph.evidence import ANSWERS, numbered
from app.graph.state import ChatState, GraphDeps, asked
from app.llm.schemas import DocumentGrades

logger = logging.getLogger(__name__)


def decide(grades: list[str], sufficient: bool) -> str:
    if sufficient and any(grade in ANSWERS for grade in grades):
        return "correct"
    if any(grade in ANSWERS or grade == "partial" for grade in grades):
        return "ambiguous"
    return "incorrect"


async def _grade(
    state: ChatState, deps: GraphDeps, hadiths: list[Hadith], kept: list[Hadith]
) -> tuple[dict[str, str], set[str], DocumentGrades]:
    """Grades by hadith id, the ids that mention the topic, and the whole result."""
    # Short numbers instead of ids: most of the waiting time is the model writing its reply.
    data = {"question": asked(state), "hadiths": numbered(hadiths)}
    if kept:
        data["already_kept"] = numbered(kept, start=len(hadiths) + 1)
    result = await deps.llm.structured("grade_documents", data, DocumentGrades)
    ids = {n: h.hadith_id for n, h in enumerate([*hadiths, *kept], 1)}
    new = {n: h.hadith_id for n, h in enumerate(hadiths, 1)}
    grades = {new[row.hadith]: row.grade for row in result.grades if row.hadith in new}
    return grades, {ids[n] for n in result.mentioned_in if n in ids}, result


async def grade_documents(state: ChatState, deps: GraphDeps) -> dict:
    ids = state["candidate_ids"]
    # Earlier grades stand. Only new hadiths are graded, which keeps every later round short.
    earlier = [row for row in state["document_grades"] if row["hadith_id"] in state["kept_ids"]]
    if not ids:
        return {"retrieval_state": decide([row["grade"] for row in earlier], False)}
    kept, hadiths = await asyncio.gather(
        asyncio.to_thread(deps.store.get_many, state["kept_ids"]),
        asyncio.to_thread(deps.store.get_many, ids),
    )
    size = deps.settings.grading_batch
    batches = [hadiths[i : i + size] for i in range(0, len(hadiths), size)]
    done = await asyncio.gather(*(_grade(state, deps, batch, kept) for batch in batches), return_exceptions=True)
    failed = [result for result in done if isinstance(result, BaseException)]
    # The hadiths of the other requests are enough for an answer. Without any the user is told.
    if len(failed) == len(done) or any(not isinstance(exc, AppError) for exc in failed):
        raise failed[0]
    results = [result for result in done if not isinstance(result, BaseException)]
    unread = {
        hadith.hadith_id
        for batch, result in zip(batches, done, strict=True) if isinstance(result, BaseException) for hadith in batch
    }  # fmt: skip
    if unread:
        logger.warning("%s hadiths could not be graded", len(unread))
    given = {hadith_id: grade for grades, _, _ in results for hadith_id, grade in grades.items()}
    rows = earlier + [{"hadith_id": i, "grade": given.get(i, "irrelevant")} for i in ids if i not in unread]
    by_grade = {
        grade: [row["hadith_id"] for row in rows if row["grade"] == grade]
        for grade in (*ANSWERS, "partial", "irrelevant")
    }
    answering = [i for grade in ANSWERS for i in by_grade[grade]]
    kept_ids = answering + by_grade["partial"]
    # The grader easily takes a coin for a cryptocurrency, and now and then it overlooks a mention.
    # So the router tells whether the topic is modern. The list counts if no hadith answers the question.
    named_before = bool(earlier) and state["topic_named"]
    mentioned = {hadith_id for _, found, _ in results for hadith_id in found} & set(kept_ids)
    named = not state["modern"] and bool(named_before or answering or mentioned)
    missing = dict.fromkeys(r.missing.strip() for _, _, r in results if not r.sufficient)
    # With this many good hadiths, a further search could not change what the writer is given.
    enough = len(answering) >= deps.settings.max_evidence
    return {
        "document_grades": rows,
        "kept_ids": kept_ids,
        "rejected_ids": list(dict.fromkeys(state["rejected_ids"] + by_grade["irrelevant"])),
        "topic_named": named,
        "missing": "; ".join(filter(None, missing)),
        "retrieval_state": decide(
            [row["grade"] for row in rows], enough or any(r.sufficient for _, _, r in results)
        ),
    }
