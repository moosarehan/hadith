"""Graph state. Only ids and short text are stored, never hadith records."""

from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from app.config import Settings
from app.db.hadith_store import HadithStore
from app.graph.intent import asks_for_ruling
from app.llm.provider import Llm
from app.retrieval.hybrid import HybridRetriever


class ChatState(TypedDict, total=False):
    # Kept across turns
    messages: Annotated[list[AnyMessage], add_messages]
    # Reset by prepare_turn at the start of every turn
    question: str
    standalone_question: str
    meaning: str  # the router's reading of the question, in English
    language: str
    route: str
    explain: bool
    target_ids: list[str]
    follow_up: str  # "hadith" or "answer" when the message is about something shown before
    particular: bool  # the user asks one thing about these hadiths, such as the reward
    question_number: int  # which question of the conversation a follow-up belongs to
    said_before: list[dict[str, Any]]  # statements to say again
    again: str  # how to say them again: "translate" or "simpler"
    queries: list[dict[str, Any]]
    filters: dict[str, Any]
    candidate_ids: list[str]
    other_ids: list[str]  # found only by the extra searches
    kept_ids: list[str]
    rejected_ids: list[str]
    document_grades: list[dict[str, str]]
    retrieval_state: str
    modern: bool  # the thing asked about did not exist in the time of the hadiths
    topic_named: bool  # does any hadith found speak about the topic itself?
    missing: str  # what the hadiths found so far do not answer
    rewrite_count: int
    regeneration_count: int
    draft: list[dict[str, Any]]
    used_ids: list[str]  # hadiths that the writer had something to say about
    verification: dict[str, Any]
    notices: list[str]
    status: str
    answer: list[dict[str, Any]]
    evidence_ids: list[str]
    more_ids: list[str]  # also useful, but not given to the writer


def fresh_turn() -> dict[str, Any]:
    """New default values for every per-turn field."""
    return {
        "question": "",
        "standalone_question": "",
        "meaning": "",
        "language": "en",
        "route": "",
        "explain": False,
        "target_ids": [],
        "follow_up": "",
        "particular": False,
        "question_number": 0,
        "said_before": [],
        "again": "",
        "queries": [],
        "filters": {},
        "candidate_ids": [],
        "other_ids": [],
        "kept_ids": [],
        "rejected_ids": [],
        "document_grades": [],
        "retrieval_state": "",
        "modern": False,
        "topic_named": True,
        "missing": "",
        "rewrite_count": 0,
        "regeneration_count": 0,
        "draft": [],
        "used_ids": [],
        "verification": {},
        "notices": [],
        "status": "",
        "answer": [],
        "evidence_ids": [],
        "more_ids": [],
    }


def asked(state: ChatState) -> str:
    """The question as the model should read it.

    A Roman Urdu word can be read in several ways. If every step read it for itself, one of them
    would take "walid" (father) for a man's name, so all of them get the reading of the router.
    """
    if state["language"] == "roman_ur" and state["meaning"]:
        return state["meaning"]
    return state["standalone_question"]


def is_ruling(state: ChatState) -> bool:
    """Does the reply have to say that it is no ruling?"""
    return (
        state["route"] == "fatwa"
        or "not_a_ruling" in state["notices"]
        or (state["route"] == "exact_lookup" and asks_for_ruling(state["question"]))
    )


@dataclass(frozen=True)
class GraphDeps:
    store: HadithStore
    retriever: HybridRetriever
    llm: Llm
    settings: Settings
