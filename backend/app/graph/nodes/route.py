"""Adaptive routing. Deterministic parsing first, then the LLM; when in doubt, retrieve."""

import asyncio
import logging
from collections.abc import Sequence
from itertools import zip_longest
from typing import Any

from app.corpus.citations import parse_references
from app.errors import AppError
from app.graph.intent import asks_for_ruling, names_chapter, wants_explanation, wants_text_only
from app.graph.state import ChatState, GraphDeps
from app.language import in_script
from app.llm.schemas import KnownHadith, Recall, RewrittenQueries, RouteDecision
from app.retrieval.words import Vocabulary

logger = logging.getLogger(__name__)
MORE_HADITHS = 16  # recalled ones that are searched
RECALLS = ("recall", "recall_again")  # the same request to two models
# Seconds after the router is done. The search also works without them, but finds fewer sides of a topic.
RECALL_WAIT = 11.0
SECOND_RECALL_WAIT = 4.0  # for the other model, once one has named enough
ENOUGH_RECALLED = 6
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
    # Another request at the same time: what the sides of the topic are and which hadiths a teacher would tell.
    recalling = [] if parsed.references else [asyncio.create_task(_recall(task, data, deps)) for task in RECALLS]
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
    except BaseException:  # the user pressed stop
        for task in recalling:
            task.cancel()
        raise
    chosen = decision.route
    if chosen == "exact_lookup" and not parsed.references:
        chosen = "hadith_topic"
    if chosen == "hadith_topic" and asks_for_ruling(question):
        chosen = "fatwa"  # the reply must say that it is not a ruling, whatever the router thinks
    recalled = await _in_time(recalling, needed=chosen not in ("general", "exact_lookup"))
    decision.meaning = decision.meaning.strip() or recalled.asks.strip()
    return {
        "route": chosen,
        "explain": decision.explain,
        "meaning": decision.meaning.strip(),
        "modern": decision.modern,
        "queries": [_queries(decision, recalled, question, words)],
        "filters": {
            "collections": list(decision.collections),
            # The router likes to name a chapter for every topic. Only the user may ask for one.
            "chapter": decision.chapter.strip() if names_chapter(question) else "",
            "authenticity": list(decision.authenticity),
        },
    }


async def _recall(task: str, data: dict[str, Any], deps: GraphDeps) -> Recall:
    try:
        return await deps.llm.structured(task, data, Recall)
    except AppError:
        logger.warning("%s brought no known hadiths", task)
        return Recall()


async def _in_time(recalling: "Sequence[asyncio.Task[Recall]]", needed: bool) -> Recall:
    """The hadiths that both models recalled, in turns, or what there is when the time is over."""
    waiting, seconds, count = set(recalling), RECALL_WAIT, 0
    ends = asyncio.get_running_loop().time() + RECALL_WAIT
    while needed and waiting and seconds > 0:
        done, waiting = await asyncio.wait(waiting, timeout=seconds, return_when=asyncio.FIRST_COMPLETED)
        seconds = ends - asyncio.get_running_loop().time()
        count += sum(len(task.result().hadiths) for task in done)
        if count >= ENOUGH_RECALLED:
            seconds = min(seconds, SECOND_RECALL_WAIT)
    results = [task.result() for task in recalling if task.done()]
    for task in waiting:
        task.cancel()
    turns = zip_longest(*(result.hadiths for result in results))
    asks = next((result.asks for result in results if result.asks), "")
    return Recall(asks=asks, hadiths=[h for turn in turns for h in turn if h])


def _queries(decision: RouteDecision, recalled: Recall, question: str, words: Vocabulary) -> dict[str, Any]:
    return {
        "en": decision.query_en.strip() or decision.meaning.strip() or question,
        "ur": searchable(decision.query_ur, "ur", words) or question,
        "asked": as_asked(decision, words),
        "more": known_hadiths(recalled.hadiths, words),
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
    different = {texts["ar"] or texts["en"]: texts for texts in reversed(found)}  # the first one stays
    return [texts for texts in found if any(texts.values()) and different[texts["ar"] or texts["en"]] is texts][
        :MORE_HADITHS
    ]


def searchable(text: str, language: str, words: Vocabulary) -> str:
    """A query in the spelling and the script of the hadiths."""
    text = in_script(text, language)
    return words.corrected(text) if language == "ur" else text
