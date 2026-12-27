"""Request and response bodies."""

import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.db.hadith_store import Hadith
from app.notices import hadith_notices


def _no_control_characters(value: str) -> str:
    if any(unicodedata.category(char) == "Cc" and char not in "\n\r\t" for char in value):
        raise ValueError("control characters are not allowed")
    if not value.strip():
        raise ValueError("must not be blank")
    return value


def _single_line(value: str) -> str:
    if any(char in value for char in "\n\r\t"):
        raise ValueError("must be a single line")
    return _no_control_characters(value)


Title = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_single_line)]
MessageText = Annotated[
    str, Field(min_length=1, max_length=4000), AfterValidator(_no_control_characters)
]
Status = Literal["answered", "evidence_only", "not_found", "needs_clarification", "general"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterIn(StrictModel):
    email: EmailStr
    password: SecretStr = Field(min_length=10, max_length=128)


class RefreshIn(StrictModel):
    refresh_token: SecretStr = Field(min_length=1, max_length=512)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: str
    email: str
    created_at: str


class ConversationIn(StrictModel):
    title: Title = "New conversation"


class RenameIn(StrictModel):
    title: Title


class MessageIn(StrictModel):
    message: MessageText


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class ConversationPage(BaseModel):
    items: list[ConversationOut]
    total: int
    limit: int
    offset: int


class GradeOut(BaseModel):
    scholar: str
    grade: str
    grade_class: str


class HadithOut(BaseModel):
    hadith_id: str
    citation: str
    chapter: str | None
    text_ar: str | None
    text_en: str | None
    text_ur: str | None
    authenticity: str
    authenticity_label: str
    grades: list[GradeOut]
    notices: list[str]

    @classmethod
    def from_hadith(cls, hadith: Hadith) -> "HadithOut":
        return cls(
            hadith_id=hadith.hadith_id,
            citation=hadith.citation_label,
            chapter=hadith.chapter_name,
            text_ar=hadith.text_ar,
            text_en=hadith.text_en,
            text_ur=hadith.text_ur,
            authenticity=hadith.authenticity,
            authenticity_label=AUTHENTICITY_LABELS[hadith.authenticity],
            grades=[
                GradeOut(scholar=g.scholar, grade=g.grade_raw, grade_class=g.grade_class)
                for g in hadith.grades
            ],
            notices=hadith_notices(hadith),
        )


AUTHENTICITY_LABELS = {
    "sahih_by_collection": "Sahih (by inclusion in the collection)",
    "sahih": "Sahih",
    "hasan": "Hasan",
    "daif": "Daif (weak)",
    "disputed": "Disputed between scholars",
    "mawdu": "Mawdu (fabricated)",
    "ungraded": "No usable grade",
}


class StatementOut(BaseModel):
    text: str
    citations: list[str]


class AnswerOut(BaseModel):
    message_id: str
    route: str
    status: Status
    answer: list[StatementOut]
    hadiths: list[HadithOut]
    more_hadiths: list[HadithOut]  # also about the question, but not used for the answer
    notices: list[str]


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    text: str | None = None
    answer: AnswerOut | None = None


class ConversationDetail(ConversationOut):
    messages: list[HistoryItem]


class CollectionOut(BaseModel):
    id: str
    name: str
    count: int
