"""Structured outputs. The LLM returns ids and short text, never hadith text."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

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


class KnownHadith(BaseModel):
    """What the model remembers of a hadith. It is only compared with the stored texts, never shown."""

    arabic: str = Field("", description="3 to 6 words in a row of its Arabic text that no other hadith has")
    english: str = Field(description="the same hadith in at most 12 plain English words")


class RouteDecision(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "required": [
                "meaning", "route", "topic_en", "topic_ur", "topic_ar", "modern",
                "query_en", "query_ur", "asked_ar", "asked_en", "asked_ur", "other_hadiths",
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
    asked_ar: str = Field("", description="the question as a Companion would have asked the Prophet")
    asked_en: str = Field("", description="the same sentence in English")
    asked_ur: str = Field("", description="the same sentence in Urdu script")
    other_hadiths: list[KnownHadith] = Field(
        default_factory=list, description="5 well-known hadiths that answer the question, to search for them"
    )
    collections: list[Collection] = Field(default_factory=list)
    chapter: str = ""
    authenticity: list[Authenticity] = Field(default_factory=list)


class GeneralAnswer(BaseModel):
    answer: str
    needs_retrieval: bool


class DocumentGrade(BaseModel):
    model_config = ConfigDict(json_schema_extra={"required": ["hadith", "answer", "grade"]})

    hadith: int = Field(description="the number of the hadith")
    answer: str = Field(
        "", description="the answer to the question that stands in this hadith, in 3 to 10 words; empty if none does"
    )
    grade: Literal["direct", "relevant", "partial", "irrelevant"]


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


_AT_MOST: dict[str, JsonValue] = {"maxItems": 16}


class BestHadiths(BaseModel):
    """Numbers of hadiths. Without a limit the model now and then goes on writing numbers without an end."""

    repeats: list[int] = Field(
        default_factory=list, description="they only say again what another one says", json_schema_extra=_AT_MOST
    )
    best: list[int] = Field(
        description="they answer exactly the question, the most direct one first", json_schema_extra=_AT_MOST
    )
    also: list[int] = Field(
        default_factory=list, description="they answer a side of it", json_schema_extra=_AT_MOST
    )
    other_subject: list[int] = Field(
        default_factory=list, description="all that are left: they are about something else", json_schema_extra=_AT_MOST
    )


class RewrittenQueries(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "required": ["query_en", "query_ur", "asked_ar", "asked_en", "asked_ur", "other_hadiths"]
        }
    )

    query_en: str = Field(min_length=1)
    query_ur: str = Field(min_length=1)
    asked_ar: str = ""
    asked_en: str = ""
    asked_ur: str = ""
    other_hadiths: list[KnownHadith] = Field(
        default_factory=list, description="5 more well-known hadiths that answer the question"
    )


MOST_STEPS = 9  # of a long story


class Statement(BaseModel):
    text: str = Field(min_length=1)
    hadith_ids: list[str] = Field(min_length=1)


class Draft(BaseModel):
    """An empty list means: the supplied hadiths do not answer the question."""

    statements: list[Statement]


class HardWord(BaseModel):
    word: str = Field(description="as it stands in the statements")
    meaning: str = Field(description="what it means, in 3 to 12 easy words of the answer language")


class Explanation(Draft):
    """The first two fields make the model take the hadith apart before it writes. Nobody else reads them."""

    model_config = ConfigDict(json_schema_extra={"required": ["parts", "pictures", "statements", "hard_words"]})

    parts: str = Field(
        "", description="what the hadith says, part by part in its order, in short English: '1. ... 2. ...'"
    )
    pictures: str = Field(
        "",
        description="comparisons, gestures and figures of speech of the hadith,"
        " as 'picture = what it tells the reader; ...', in English",
    )
    statements: list[Statement]
    # Told to explain words in passing, the model listed them and then forgot them. So code puts them in.
    hard_words: list[HardWord] = Field(default_factory=list, json_schema_extra={"maxItems": 2})


class Step(BaseModel):
    model_config = ConfigDict(json_schema_extra={"required": ["scene", "hadith_id", "text"]})

    scene: int = Field(description="the number of the scene that it tells")
    hadith_id: str
    text: str = Field(min_length=1, description="this scene in the answer language, in one or two short easy sentences")


class LongExplanation(BaseModel):
    """The explanation of a long story. Only the opening and the steps are read.

    A model that writes at once tells every scene of the beginning and presses the end into one sentence. So it
    first goes through the whole hadith and then chooses among numbers, which also tell the right order.
    """

    model_config = ConfigDict(json_schema_extra={"required": [
        "scenes", "opening", "needed_of_the_beginning", "needed_of_the_middle", "needed_of_the_end", "steps",
    ]})

    scenes: list[str] = Field(
        default_factory=list, json_schema_extra={"maxItems": 30},
        description="all scenes from the first to the very last one, in the order of the hadith, each as"
        " '<number>. <4 to 14 English words>'",
    )
    opening: str = Field(
        min_length=1, description="one short sentence in the answer language: what the whole story is about"
    )
    # Asked for one list, the model takes the first numbers or, told to begin at the end, the last ones.
    needed_of_the_beginning: list[int] = Field(
        default_factory=list, json_schema_extra={"maxItems": 2}, description="numbers of scenes: how it goes on after the opening"
    )
    needed_of_the_middle: list[int] = Field(
        default_factory=list, json_schema_extra={"maxItems": 3}, description="what changes something"
    )
    needed_of_the_end: list[int] = Field(
        default_factory=list, json_schema_extra={"maxItems": 3}, description="how it ends, the last scene among them"
    )
    steps: list[Step] = Field(
        json_schema_extra={"maxItems": MOST_STEPS + 2}, description="one step for each needed scene"
    )


class RepairedStatement(Statement):
    statement: int = Field(description="the number of the statement that this replaces")


class OwnWord(BaseModel):
    word: str = Field(description="the word as it was given")
    own: str = Field(description="what has to stand in its place, in the language and script of the text")


class OwnWords(BaseModel):
    words: list[OwnWord]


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
