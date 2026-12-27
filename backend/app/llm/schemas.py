"""Structured outputs. The LLM returns ids and short text, never hadith text."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Route = Literal["exact_lookup", "hadith_topic", "fatwa", "general"]
Collection = Literal["bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah"]
Authenticity = Literal["sahih_by_collection", "sahih", "hasan", "daif", "disputed", "ungraded"]


class ContextualizedQuestion(BaseModel):
    # The model leaves out what the schema does not require, so it is asked for every field.
    model_config = ConfigDict(
        json_schema_extra={
            "required": [
                "earlier_topic", "hadith_positions", "asks_for", "standalone_question", "needs_clarification",
            ]
        }
    )

    earlier_topic: str = Field("", description="what the user asked about before, in a few words")
    hadith_positions: list[int] = Field(
        default_factory=list, description="positions of the shown hadiths that the message is about"
    )
    asks_for: Literal["explanation", "something_else"] = "something_else"
    standalone_question: str
    needs_clarification: bool = False
    clarifying_question: str = ""


class RouteDecision(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "required": [
                "meaning", "route", "topic_en", "topic_ur", "topic_ar", "modern",
                "query_en", "query_ur", "query_ar", "other_queries",
            ]
        }
    )  # fmt: skip

    meaning: str = Field("", description="the message as one plain English question")
    route: Route
    explain: bool = False
    topic_en: str = Field("", description="the thing asked about, in 1 to 3 English words")
    topic_ur: str = Field("", description="the same in Urdu script")
    topic_ar: str = Field("", description="the same in the Arabic of the hadiths")
    modern: bool = Field(False, description="was this thing unknown in the Prophet's time?")
    query_en: str = ""
    query_ur: str = ""
    query_ar: str = ""
    other_queries: list[str] = Field(
        default_factory=list, description="2 or 3 short English searches, each for another hadith"
    )
    collections: list[Collection] = Field(default_factory=list)
    chapter: str = ""
    authenticity: list[Authenticity] = Field(default_factory=list)


class GeneralAnswer(BaseModel):
    answer: str
    needs_retrieval: bool


class DocumentGrade(BaseModel):
    hadith: int = Field(description="the number of the hadith")
    grade: Literal["relevant", "partial", "irrelevant"]


class DocumentGrades(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"required": ["grades", "asked_about", "mentioned_in", "sufficient", "missing"]}
    )

    grades: list[DocumentGrade]
    asked_about: str = Field(description="the thing the question asks about, in a few words")
    mentioned_in: list[int] = Field(description="numbers of up to 3 hadiths that mention that thing")
    sufficient: bool
    missing: str = Field(
        "", description="what no hadith here answers, in at most 10 words; empty if sufficient"
    )


class RewrittenQueries(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"required": ["query_en", "query_ur", "query_ar", "other_queries"]}
    )

    query_en: str = Field(min_length=1)
    query_ur: str = Field(min_length=1)
    query_ar: str = ""
    other_queries: list[str] = Field(
        default_factory=list, description="2 or 3 short English searches, each for another hadith"
    )


class Statement(BaseModel):
    text: str = Field(min_length=1)
    hadith_ids: list[str] = Field(min_length=1)


class Draft(BaseModel):
    """An empty list means: the supplied hadiths do not answer the question."""

    statements: list[Statement]


class Explanation(Draft):
    """The first two fields make the model take the hadith apart before it writes. Nobody else reads them."""

    model_config = ConfigDict(json_schema_extra={"required": ["parts", "hard_words", "statements"]})

    parts: str = Field(
        "", description="what the hadith says, part by part in its order, in short English: '1. ... 2. ...'"
    )
    hard_words: str = Field(
        "", description="words of the hadith that a child of twelve may not know, as 'word = plain meaning; ...'"
    )


class RepairedStatement(Statement):
    statement: int = Field(description="the number of the statement that this replaces")


class Repairs(BaseModel):
    statements: list[RepairedStatement]


class WordCheck(BaseModel):
    word: str
    english: str = Field(description="what this word itself means, not what the hadith says")
    hadith_has: str = Field(description="what the hadith says in its place, in English")
    fits: bool = Field(description="do both mean the same thing or the same person here?")


class StatementCheck(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"required": ["statement", "says", "new_words", "verdict", "correction", "helps"]}
    )

    statement: int = Field(description="the number of the statement")
    says: str = Field("", description="the statement in literal English, word by word, with its slips")
    new_words: list[WordCheck] = Field(
        default_factory=list, description="one row for each of the new_words given with the statement"
    )
    verdict: Literal["right", "condition_missing", "changed", "not_stated"]
    correction: str = Field(
        "", description="empty if right, else one full English sentence for the writer: which words of"
        " the statement are false and what the hadith says there"
    )
    helps: bool = Field(True, description="does it help to answer the question?")


class VerificationResult(BaseModel):
    checks: list[StatementCheck]
