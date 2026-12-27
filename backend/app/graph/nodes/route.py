"""Adaptive routing. Deterministic parsing first, then the LLM; when in doubt, retrieve."""

import asyncio
import logging
from collections.abc import Sequence
from typing import Any

from app.corpus.citations import parse_references
from app.errors import AppError
from app.graph.intent import asks_for_ruling, names_chapter, wants_explanation, wants_text_only
from app.graph.state import ChatState, GraphDeps
from app.language import in_script
from app.llm.schemas import KnownHadith, RewrittenQueries, RouteDecision
from app.retrieval.words import Vocabulary

logger = logging.getLogger(__name__)
MORE_HADITHS = 5
NAMED_WAIT = 6.0  # seconds


async def route(state: ChatState, deps: GraphDeps) -> dict:
    if state["target_ids"]:
        return {"route": "exact_lookup"}
    question = state["standalone_question"]
    parsed = parse_references(question)
    if parsed.references:
        if wants_text_only(parsed.remainder):
            return {"route": "exact_lookup", "explain": False}
        if wants_explanation(parsed.remainder):
            return {"route": "exact_lookup", "explain": True}
    data: dict[str, Any] = {"question": question}
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    if state["language"] == "roman_ur" and (possible := words.possible_words(question)):
        data["possible_words"] = possible
    try:
        # Whoever names a hadith gets it, so the model may only add what is wanted with it, if it is quick.
        async with asyncio.timeout(NAMED_WAIT if parsed.references else None):
            decision = await deps.llm.structured("route", data, RouteDecision)
    except (AppError, TimeoutError):
        if parsed.references:
            # The user named the hadith, so no search is needed to find it.
            return {"route": "exact_lookup", "explain": True}
        logger.warning("router failed; using hadith_topic")
        decision = RouteDecision(route="hadith_topic")
    chosen = decision.route
    if chosen == "exact_lookup" and not parsed.references:
        chosen = "hadith_topic"
    if chosen == "hadith_topic" and asks_for_ruling(question):
        chosen = "fatwa"  # the reply must say that it is not a ruling, whatever the router thinks
    return {
        "route": chosen,
        "explain": decision.explain,
        "meaning": decision.meaning.strip(),
        "modern": decision.modern,
        "queries": [_queries(decision, question, words)],
        "filters": {
            "collections": list(decision.collections),
            # The router likes to name a chapter for every topic. Only the user may ask for one.
            "chapter": decision.chapter.strip() if names_chapter(question) else "",
            "authenticity": list(decision.authenticity),
        },
    }


def _queries(decision: RouteDecision, question: str, words: Vocabulary) -> dict[str, Any]:
    return {
        "en": decision.query_en.strip() or decision.meaning.strip() or question,
        "ur": searchable(decision.query_ur, "ur", words) or question,
        "asked": as_asked(decision, words),
        "more": known_hadiths(decision.other_hadiths, words),
        "topic": [
            searchable(decision.topic_ar, "ar", words),
            decision.topic_en.strip(),
            searchable(decision.topic_ur, "ur", words),
        ],
    }


def as_asked(result: RouteDecision | RewrittenQueries, words: Vocabulary) -> list[str]:
    """The question as a Companion would have asked it, in Arabic, English and Urdu."""
    return [
        searchable(result.asked_ar, "ar", words),
        result.asked_en.strip(),
        searchable(result.asked_ur, "ur", words),
    ]


def known_hadiths(hadiths: Sequence[KnownHadith], words: Vocabulary) -> list[dict[str, str]]:
    """What the model remembers of other hadiths, to compare it with the stored texts."""
    found = [{"ar": searchable(h.arabic, "ar", words), "en": h.english.strip()} for h in hadiths]
    return [texts for texts in found if any(texts.values())][:MORE_HADITHS]


def searchable(text: str, language: str, words: Vocabulary) -> str:
    """A query in the spelling and the script of the hadiths."""
    text = in_script(text, language)
    return words.corrected(text) if language == "ur" else text
