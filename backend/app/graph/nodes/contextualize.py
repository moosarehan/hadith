"""Short-term memory: turn a follow-up into a question that stands alone."""

import asyncio

from app.corpus.citations import parse_references
from app.graph.intent import asks_authenticity, wants_text_only
from app.graph.state import ChatState, GraphDeps
from app.language import foreign_words
from app.llm.provider import StructuredOutputError
from app.llm.schemas import ContextualizedQuestion
from app.notices import message

HISTORY_MESSAGES = 6


async def contextualize(state: ChatState, deps: GraphDeps) -> dict:
    history = state["messages"][:-1][-HISTORY_MESSAGES:]
    question = state["question"]
    if not history or parse_references(question).references:
        return {}
    shown = await asyncio.to_thread(deps.store.get_many, state.get("last_hadith_ids", []))
    data = {
        "conversation": [{"role": m.type, "text": m.text} for m in history],
        "hadiths_shown_last": [
            {"position": n, "citation": h.citation_label} for n, h in enumerate(shown, start=1)
        ],
        "latest_message": question,
    }
    try:
        result = await deps.llm.structured("contextualize", data, ContextualizedQuestion)
    except StructuredOutputError:
        return {}
    if result.needs_clarification:
        text, language = result.clarifying_question.strip(), state["language"]
        if not text or foreign_words(text, language, allowed=question):
            text = message("clarify", language)
        return {
            "status": "needs_clarification",
            "answer": [{"text": text, "hadith_ids": []}],
        }
    positions = [n for n in dict.fromkeys(result.hadith_positions) if 1 <= n <= len(shown)]
    return {
        "standalone_question": result.standalone_question.strip() or question,
        "target_ids": [shown[n - 1].hadith_id for n in positions],
        # The stored grades answer a question about authenticity. The model never judges it.
        "explain": bool(positions)
        and not wants_text_only(question)
        and not asks_authenticity(question),
    }
