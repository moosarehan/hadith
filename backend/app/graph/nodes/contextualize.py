"""Short-term memory: find the hadith that a follow-up means, or make its question stand alone."""

import asyncio

from app.corpus.citations import parse_references
from app.errors import AppError
from app.graph.intent import asks_authenticity, asks_for_one_thing, asks_something_particular, wants_text_only
from app.graph.memory import CARRIED, Memory, Target, Turn, find_target, named_places, recall
from app.graph.state import ChatState, GraphDeps
from app.language import foreign_words
from app.llm.schemas import ContextualizedQuestion
from app.notices import message

HISTORY_MESSAGES = 6


async def contextualize(state: ChatState, deps: GraphDeps) -> dict:
    history = state["messages"][:-1]
    question = state["question"]
    if not history or parse_references(question).references:
        return {}
    memory = recall(history)
    if target := find_target(question, memory):
        return _about(target, state)
    return await _ask_model(state, deps, memory)


def _about(target: Target, state: ChatState) -> dict:
    """Code has understood the message by itself."""
    if target.problem or target.turn is None:
        text = message(target.problem or "clarify", state["language"]).format(count=target.count)
        return {"status": "needs_clarification", "answer": [{"text": text, "hadith_ids": []}]}
    whole = target.kind == "answer"
    return _shown(target.turn, list(target.ids), target.kind) | {
        # What the whole answer is about is said by the question that it belongs to.
        "standalone_question": target.turn.question if whole else state["question"],
        "more_ids": list(target.turn.more) if whole else [],
        "explain": target.explain,
        "again": target.again,
        "said_before": list(target.said),
    }


def _shown(turn: Turn, ids: list[str], kind: str) -> dict:
    carried = [key for key in CARRIED if key in turn.notices]
    if turn.route == "fatwa" and "not_a_ruling" not in carried:
        carried.append("not_a_ruling")
    if kind == "hadith":  # these two speak about an answer as a whole
        carried = [key for key in carried if key == "not_a_ruling"]
    return {
        "target_ids": ids,
        "follow_up": kind,
        "question_number": turn.number,
        "topic_named": "related_only" not in carried,
        "notices": carried,
    }


async def _ask_model(state: ChatState, deps: GraphDeps, memory: Memory) -> dict:
    question = state["question"]
    turn = memory.numbered()
    ids = list(turn.ids) if turn else []
    latest = list(memory.last.evidence) if memory.last else []
    if len(latest) != 1:
        latest = []
    ids += [i for i in latest if i not in ids]  # looked up by its reference, so not in the list
    shown = await asyncio.to_thread(deps.store.get_many, ids)
    data = {
        "conversation": [
            {"role": m.type, "text": m.text} for m in state["messages"][:-1][-HISTORY_MESSAGES:]
        ],
        "hadiths_shown": [
            {"position": n, "citation": h.citation_label}
            | ({"explained_last": True} if h.hadith_id in latest else {})
            for n, h in enumerate(shown, start=1)
        ],
        "latest_message": question,
    }
    named = named_places(question) if turn else ()
    named = tuple(turn.visible if place < 1 else place for place in named) if turn else ()
    try:
        result = await deps.llm.structured("contextualize", data, ContextualizedQuestion)
    except AppError:
        if not named or max(named) > len(shown):
            return {}
        result = ContextualizedQuestion(standalone_question=question, hadith_positions=list(named))
    if result.needs_clarification:
        text, language = result.clarifying_question.strip(), state["language"]
        if not text or foreign_words(text, language, allowed=question):
            text = message("clarify", language)
        return {
            "status": "needs_clarification",
            "answer": [{"text": text, "hadith_ids": []}],
        }
    positions = [n for n in dict.fromkeys(result.hadith_positions) if 1 <= n <= len(shown)]
    if positions and named and max(named) <= len(shown):
        positions = list(named)  # the user has counted, so the model need not
    update: dict = {"standalone_question": result.standalone_question.strip() or question}
    if positions and (belongs := turn or memory.last):
        update |= _shown(belongs, [shown[n - 1].hadith_id for n in positions], "hadith")
        # The stored grades answer a question about authenticity. The model never judges it.
        update["explain"] = not wants_text_only(question) and not asks_authenticity(question)
        # The model knows the words that the lists of code lack.
        explanation = (
            result.asks_for == "explanation" and update["explain"] and not asks_for_one_thing(question)
        )
        update["particular"] = not explanation and asks_something_particular(question)
    return update
