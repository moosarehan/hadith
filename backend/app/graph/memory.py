"""Short-term memory: which hadiths this conversation has shown, and which of them a message means.

The answers of a conversation are saved with their hadith ids, so the numbers on the screen can always
be counted again. Code does that, because a model that counts wrong would explain another hadith.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from langchain_core.messages import AIMessage, AnyMessage

from app.corpus.citations import COLLECTION_NAMES
from app.graph.intent import wants_explanation, wants_text_only
from app.language import LANGUAGE_WORDS, requested_language
from app.ordinals import LAST, count_word, figure, ordinal, word_set, words_of

CARRIED = ("related_only", "partial_evidence", "not_a_ruling")  # notices that stay true

_HADITH = word_set(
    "hadith hadees hadis hadeeth hadeesein hadithein ahadith ahadees hadiths حدیث احادیث حدیثیں حديث الحديث"
    " हदीस हदीसें हदीसों अहादीस"
)
_ONE = word_set("one ones wali wala wale waali walli والی والا والے वाली वाला वाले")
_QUESTION = word_set(
    "question questions quest sawal sawaal answer answers jawab jawaab reply سوال سوالات جواب کوئسچن"
    " सवाल जवाब क्वेश्चन क्वेश्चंस प्रश्न उत्तर السؤال الجواب سؤال"
)
_NUMBER = word_set("number no num nmbr nambar نمبر नंबर नम्बर رقم")
_ALL = word_set(
    "all every each sab sabhi sari saari sare saare tamam tamaam poori puri سب سبھی ساری سارے تمام सब सभी सारी सारे तमाम"
    " كل جميع"
)
# "Hadith 1, 2 and 3, all three". Without the numbers it does not say which.
_TOGETHER = word_set(
    "both dono donon teeno teenon teno tenon tino tinon charo charon chaaro chaaron paancho panchon"
    " دونوں تینوں چاروں پانچوں दोनों दोनो तीनों तीनो चारों चारो पांचों كلاهما"
)
_NEXT = word_set("next agli agla agle اگلی اگلا اگلے अगली अगला अगले नेक्स्ट التالي التالية")
_THIS = word_set("is iss it this isko isay ise iski iska اس اسے اسکو اسکی یہ इस इसे इसको इसकी هذا هذه")
_ANOTHER = word_set(
    "koi another any other some new nayi nai mazeed کوئی مزید نئی कोई नई दूसरा और_ आخر آخر أخرى ever"
)
_ABOUT = word_set("about on regarding concerning عن")
_COLLECTIONS = word_set(
    " ".join([*COLLECTION_NAMES, "abu dawud dawood tirmizi nasai majah بخاری مسلم داود ترمذی نسائی ماجہ"
              " बुखारी मुस्लिम दाऊद तिर्मिज़ी नसाई माजा"])
)  # fmt: skip


@dataclass(frozen=True)
class Turn:
    """An answer that showed hadiths."""

    number: int  # of the question that it belongs to, from 1
    question: str
    ids: tuple[str, ...]  # in the order of the screen
    visible: int  # so many of them stand on the screen before "show more" is used
    evidence: tuple[str, ...]
    more: tuple[str, ...]
    statements: tuple[dict, ...]
    follow_up: str  # "" for a question, "hadith" for a few hadiths of a list, "answer" for all of it
    route: str
    notices: tuple[str, ...]


@dataclass(frozen=True)
class Memory:
    turns: tuple[Turn, ...] = ()
    questions: int = 0
    last_shown: bool = False  # did the reply just before show hadiths?

    @property
    def lists(self) -> list[Turn]:
        return [turn for turn in self.turns if turn.follow_up != "hadith"]

    @property
    def last(self) -> Turn | None:
        return self.turns[-1] if self.turns and self.last_shown else None

    def numbered(self, question: int | None = None) -> Turn | None:
        """The list that "the second hadith" counts in."""
        lists = [t for t in self.lists if question in (None, LAST, t.number)]
        if not lists:
            return None
        newest = lists[-1]
        if question is None and newest.route == "exact_lookup" and len(newest.ids) == 1:
            # A single hadith was looked up in between. Nobody counts in a list of one.
            return next((turn for turn in reversed(lists) if len(turn.ids) > 1), newest)
        return newest


def screen_order(payload: dict) -> list[str]:
    """The website shows the hadiths in the order in which the statements cite them, the rest after."""
    shown = payload["evidence_ids"]
    cited = [i for s in payload["answer"] for i in s["hadith_ids"] if i in shown]
    return list(dict.fromkeys([*cited, *shown]))


def recall(messages: Sequence[AnyMessage]) -> Memory:
    turns: list[Turn] = []
    questions, asked, last_shown = 0, "", False
    for message in messages:
        if not isinstance(message, AIMessage):
            asked = message.text
            continue
        payload = message.additional_kwargs.get("payload") or {}
        last_shown = False
        if payload.get("status") in (None, "general", "needs_clarification"):
            continue
        memory = Memory(tuple(turns))
        order = screen_order(payload)
        kind = payload.get("follow_up", _guess_kind(payload, memory))
        base = memory.numbered(payload.get("question_number")) if kind else None
        if not base:
            kind, questions = "", questions + 1
        if not order:
            continue
        more = tuple(payload.get("more_ids", ()))
        turns.append(Turn(
            number=base.number if base else questions,
            question=base.question if base else asked,
            ids=tuple(dict.fromkeys([*order, *more])),
            visible=len(order),
            evidence=tuple(payload["evidence_ids"]),
            more=more,
            statements=tuple(s for s in payload["answer"] if s["hadith_ids"]),
            follow_up=kind,
            route=payload["route"],
            notices=tuple(payload.get("notice_keys", ())),
        ))  # fmt: skip
        last_shown = True
    return Memory(tuple(turns), questions, last_shown)


def _guess_kind(payload: dict, memory: Memory) -> str:
    """For answers that were saved before follow-ups were marked."""
    known = memory.numbered()
    few = set(payload["evidence_ids"])
    return "hadith" if known and payload["route"] == "exact_lookup" and few < set(known.ids) else ""


@dataclass(frozen=True)
class Pointer:
    """What a message says about hadiths shown before, in numbers."""

    places: tuple[int, ...] = ()
    question: int | None = None
    everything: bool = False
    following: bool = False


def read_pointer(text: str) -> Pointer | None:
    """The numbers in a message, each with the noun it belongs to. None if they are not clear."""
    words = [word for word in words_of(text) if word not in _NUMBER]
    numbers = {n: found for n in range(len(words)) if (found := _number(words, n, text)) is not None}
    nouns = {n: "question" if w in _QUESTION else "hadith" for n, w in enumerate(words) if w in _QUESTION | _HADITH}
    places: list[int] = []
    questions: list[int] = []
    taken: set[int] = set()  # nouns that have a number
    for n in sorted(numbers):
        before = next((m for m in sorted(nouns, reverse=True) if m < n), None)
        after = next((m for m in sorted(nouns) if m > n), None)
        close = before == n - 1 and before not in taken
        # "hadith 4" and "question 1", but "the fourth hadith" and "pehle sawal"
        noun = before if close and ordinal(words[n]) is None else after
        if noun is None:
            noun = before if before is not None and before not in taken else None
        if noun is not None:
            taken.add(noun)
        (questions if noun is not None and nouns[noun] == "question" else places).append(numbers[n])
    if len(set(questions)) > 1 or 0 in places + questions:
        return None
    said = set(words)
    return Pointer(
        places=tuple(dict.fromkeys(places)),
        question=questions[0] if questions else None,
        everything=bool(said & _ALL),
        following=bool(said & _NEXT) and not places,
    )


def _number(words: list[str], n: int, text: str) -> int | None:
    word = words[n]
    if (found := ordinal(word)) is not None or (found := figure(word)) is not None:
        return found
    # "do" is two, but mostly "give", so a number in words counts only right after "number".
    named = re.search(rf"(?:{'|'.join(_NUMBER)})\W+{re.escape(word)}(?!\w)", " ".join(words_of(text)))
    return count_word(word) if named else None


def named_places(text: str) -> tuple[int, ...]:
    """The numbers in "what is the reward in the second hadith?", whatever else the message asks.

    Nothing for "koi doosri hadith" (another one), "Bukhari ki pehli hadith" or "the first hadith
    about charity": these do not count in the list on the screen.
    """
    words = [word for word in words_of(text) if word not in _NUMBER]
    if set(words) & (_ANOTHER | _COLLECTIONS):
        return ()
    for n, word in enumerate(words):
        following = words[n + 1] if n + 1 < len(words) else ""
        counted = following in _HADITH | _ONE and (ordinal(word) or figure(word)) is not None
        counted = counted or (word in _HADITH and figure(following) is not None)
        if counted:
            pointer = read_pointer(text)
            return () if set(words[n + 2 : n + 3]) & _ABOUT or not pointer else pointer.places
    return ()


@dataclass(frozen=True)
class Target:
    """What a follow-up is about. With a `problem` there is no such thing, and the user is told so."""

    turn: Turn | None = None
    ids: tuple[str, ...] = ()
    kind: str = "hadith"
    explain: bool = True
    again: str = ""
    problem: str = ""
    count: int = 0
    said: tuple[dict, ...] = ()


def _wish(text: str) -> str:
    """The message without the words that only point at something."""
    pointing = _QUESTION | _ALL | _NEXT | _TOGETHER
    return " ".join(w for w in words_of(text) if w not in pointing and count_word(w) is None)


def find_target(text: str, memory: Memory) -> Target | None:
    """The hadiths that a message such as "chauthi hadith samjhao" is about.

    None means that the words alone do not settle it, so a model has to read the conversation.
    """
    wish = _wish(text)
    explain = wants_explanation(wish)
    if not (explain or wants_text_only(wish)) or set(words_of(text)) & _COLLECTIONS:
        return None
    pointer = read_pointer(text)
    if pointer is None:
        return None
    if pointer.places or pointer.following:
        return _hadiths(pointer, memory, explain)
    if set(words_of(text)) & _TOGETHER:
        return None
    without_language = " ".join(w for w in words_of(wish) if w not in LANGUAGE_WORDS)
    only_language = explain and wants_text_only(without_language)
    if pointer.question is not None:
        turn = memory.numbered(pointer.question)
        if turn is None:
            return _no_question(memory, pointer.question)
        return _whole(turn, only_language)
    if not explain:
        return None
    if pointer.everything:
        turn = memory.numbered()
        return _whole(turn, only_language) if turn else None
    last = memory.last
    if last is None:
        return None
    if last.follow_up == "hadith" or len(last.evidence) == 1:
        target = Target(last, last.evidence)
        if not last.statements:
            return target
        if only_language:
            return replace(target, again="translate", said=last.statements)
        # Asked once more in the same language, the model would write the same sentences.
        return target if requested_language(text, alone=True) else replace(target, again="simpler", said=last.statements)
    if set(words_of(text)) & _THIS and not only_language:
        return None  # "explain it" after a list of hadiths
    return _whole(last, only_language)


def _hadiths(pointer: Pointer, memory: Memory, explain: bool) -> Target | None:
    turn = memory.numbered(pointer.question)
    if turn is None:
        if pointer.question is not None:
            return _no_question(memory, pointer.question)
        return Target(problem="clarify")
    places = pointer.places
    if pointer.following:
        last = memory.last
        if last is None or len(last.evidence) != 1 or last.evidence[0] not in turn.ids:
            return None
        places = (turn.ids.index(last.evidence[0]) + 2,)
    places = tuple(turn.visible if place == LAST else place for place in places)
    if max(places) > len(turn.ids):
        return Target(problem="no_such_hadith", count=len(turn.ids))
    return Target(turn, tuple(turn.ids[place - 1] for place in places), explain=explain)


def _no_question(memory: Memory, number: int) -> Target:
    if memory.questions and number > memory.questions:
        return Target(problem="no_such_question", count=memory.questions)
    return Target(problem="no_hadiths_there" if memory.questions else "clarify")


def _whole(turn: Turn, only_language: bool) -> Target:
    said = turn.statements if only_language else ()
    return Target(turn, turn.evidence, "answer", again="translate" if said else "", said=said)
