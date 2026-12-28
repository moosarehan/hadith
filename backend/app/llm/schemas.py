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
                "query_en", "query_ur", "asked_ar", "asked_en", "asked_ur",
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
    collections: list[Collection] = Field(default_factory=list)
    chapter: str = ""
    authenticity: list[Authenticity] = Field(default_factory=list)


class RecalledHadith(KnownHadith):
    model_config = ConfigDict(json_schema_extra={"required": ["side", "arabic", "english"]})

    side: str = Field("", description="the side of the question that it answers, in 2 to 5 English words")


class Recall(BaseModel):
    """What a teacher would tell. It is only used to search: the answer comes from the stored texts alone."""

    model_config = ConfigDict(json_schema_extra={"required": ["asks", "hadiths"]})

    asks: str = Field("", description="the question in one short English sentence")
    hadiths: list[RecalledHadith] = Field(
        default_factory=list, description="10 different well-known hadiths, each for another side of the question",
        json_schema_extra={"maxItems": 10},
    )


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


class Repeat(BaseModel):
    """As a pair, since a bare list of repeats once took in twelve of sixteen hadiths about different sides of lying."""

    hadith: int
    same_as: int = Field(description="the hadith in best or also that says the very same")


class BestHadiths(BaseModel):
    """Numbers of hadiths. Without a limit the model now and then goes on writing numbers without an end."""

    model_config = ConfigDict(json_schema_extra={"required": ["asked", "best", "also", "repeats", "other_subject"]})

    asked: str = Field(
        "", description="in at most 12 words: about whom or what the question asks, and what it wants to know"
    )
    best: list[int] = Field(
        description="they answer exactly the question, the most direct one first", json_schema_extra=_AT_MOST
    )
    also: list[int] = Field(
        default_factory=list, description="they answer a side of it", json_schema_extra=_AT_MOST
    )
    repeats: list[Repeat] = Field(default_factory=list, json_schema_extra=_AT_MOST)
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


class Answer(Draft):
    """The notes make the model read the Arabic before it writes. Nobody else reads them."""

    model_config = ConfigDict(json_schema_extra={"required": ["notes_in_english", "statements"]})

    notes_in_english: str = Field(
        "", description="one short English line for each hadith that is used: what its Arabic words say,"
        " who does what to whom and why, and where a translation differs"
    )
    statements: list[Statement]


class PointedAnswer(Draft):
    """The answer to one thing about a shown hadith. Without the first fields the model tells the hadith again,

    as if "envy is allowed for two men" were the reason why it is allowed.
    """

    model_config = ConfigDict(json_schema_extra={"required": ["wanted", "its_words", "told", "not_told", "statements"]})

    wanted: str = Field("", description="in English: the one thing that the user wants to know, such as: the reason why")
    its_words: str = Field(
        "", description="in English: the words of the hadith that tell exactly this thing; empty if there are none"
    )
    told: bool = Field(True, description="do these words really tell it, more than the question says already?")
    not_told: str = Field(
        "", description="only if told is false: one sentence in the answer language, that the hadith does not tell this"
    )
    statements: list[Statement]


class HardWord(BaseModel):
    word: str = Field(description="as it stands in the statements")
    meaning: str = Field(description="what it means, in 3 to 12 easy words of the answer language")


class Picture(BaseModel):
    """A figure of speech. Told to say what it means, the model listed it and then only repeated it in its statements."""

    hadith_id: str
    picture: str = Field(description="the comparison, gesture or figure of speech, in English")
    stands_for: str = Field(description="what it tells the reader, in plain English")
    in_easy_words: str = Field(
        description="one or two short sentences in the answer language that say what is meant, without the picture itself"
    )


class Explanation(Draft):
    """The first field makes the model take the hadith apart before it writes. Nobody else reads it."""

    model_config = ConfigDict(json_schema_extra={"required": ["parts_in_english", "pictures", "statements", "hard_words"]})

    parts_in_english: str = Field(
        "", description="what the hadith says, part by part in its order, in short English: '1. ... 2. ...'"
    )
    pictures: list[Picture] = Field(default_factory=list, json_schema_extra={"maxItems": 2})
    statements: list[Statement]
    # Told to explain words in passing, the model listed them and then forgot them. So code puts them in.
    hard_words: list[HardWord] = Field(default_factory=list, json_schema_extra={"maxItems": 2})


class Step(BaseModel):
    model_config = ConfigDict(json_schema_extra={"required": ["scenes", "hadith_id", "text"]})

    # With a mere number the model counts on and writes a step for every scene, not one for every chapter.
    scenes: str = Field(description="the scenes of the chapter that it tells, copied from chapters, such as 2-17")
    hadith_id: str
    text: str = Field(min_length=1, description="this chapter in the answer language, in one to three short easy sentences")


class LongExplanation(BaseModel):
    """The explanation of a long story. Only the opening, the steps and the hard words are read.

    A model that writes at once tells every scene of the beginning and presses the end into one sentence. One that
    chooses the scenes that matter leaves out the second of three men, or why somebody is punished at the end. So
    it goes through the whole hadith first and puts all scenes into a few chapters.
    """

    model_config = ConfigDict(json_schema_extra={"required": ["scenes", "chapters", "opening", "steps", "hard_words"]})

    scenes: list[str] = Field(
        default_factory=list, json_schema_extra={"maxItems": 30},
        description="all scenes from the first to the very last one, in the order of the hadith, each as"
        " '<number>. <4 to 14 English words>'",
    )
    chapters: list[str] = Field(
        default_factory=list, json_schema_extra={"maxItems": MOST_STEPS - 1},
        description="all scenes in 4 to 8 stretches, each as '<first scene>-<last scene>: <what happens in them, in"
        " at most 30 English words>'; the last one ends with the last scene",
    )
    opening: str = Field(
        min_length=1, description="one short sentence in the answer language: what the whole story is about"
    )
    steps: list[Step] = Field(
        json_schema_extra={"maxItems": MOST_STEPS + 2}, description="one step for each chapter"
    )
    hard_words: list[HardWord] = Field(default_factory=list, json_schema_extra={"maxItems": 4})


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
        json_schema_extra={"required": ["statement", "says", "arabic", "new_words", "verdict", "correction", "about", "helps"]}
    )

    statement: int = Field(description="the number of the statement")
    says: str = Field("", description="the statement in literal English, word by word, with its slips")
    # Without this the checker trusts a loose translation and reads over an "if not" told the wrong way round.
    arabic: str = Field(
        "", description="the 3 to 12 Arabic words that decide whether the statement is right = their literal English"
    )
    new_words: list[WordCheck] = Field(
        default_factory=list, description="one row for each of the new_words given with the statement"
    )
    verdict: Literal["right", "condition_missing", "changed", "not_stated"]
    correction: str = Field(
        "", description="empty if right, else one full English sentence for the writer: which words of"
        " the statement are false and what the hadith says there"
    )
    # Without these words "a sick man's sins are forgiven" passed for the reward of those who visit him.
    about: str = Field(
        "", description="in at most 12 words: whom or what the statement is about, and what it says of him or it"
    )
    helps: bool = Field(True, description="does it help to answer the question?")


class Objection(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"required": ["statement", "statement_says", "hadith_says", "verdict"]}
    )

    statement: int = Field(description="the number of the statement")
    statement_says: str = Field("", description="what the statement says at the point of the objection, in literal English")
    hadith_says: str = Field(
        "", description="the 3 to 15 Arabic words of the hadith at this point = their literal English"
    )
    verdict: Literal["true_objection", "false_objection"]


class Objections(BaseModel):
    objections: list[Objection]


class VerificationResult(BaseModel):
    model_config = ConfigDict(json_schema_extra={"required": ["asked", "checks"]})

    asked: str = Field("", description="in at most 12 words: about whom or what the question asks, and what it wants to know")
    checks: list[StatementCheck]
