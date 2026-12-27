import asyncio
import re

from app.errors import AppError
from app.graph.evidence import for_prompt
from app.graph.state import ChatState, GraphDeps, asked, is_ruling
from app.language import LANGUAGE_NAMES, foreign_words, in_urdu_letters, with_own_letters, written_language
from app.llm.provider import StructuredOutputError
from app.llm.schemas import Draft, Explanation, OwnWords, Repairs

_FULL_STOP = {"ur": "۔", "hi": "।"}
# A statement that begins like this speaks of somebody whom the one before it named.
_GOES_ON = re.compile(
    r"(?:(?:then|when|after|and|پھر|جب|تو|اور|फिर|जब|और)\s+)?"
    r"(?:he|she|they|him|his|her|their|وہ|انہوں|انھوں|اسے|انہیں|انھیں|اس نے|ان سے|ان کو"
    r"|वह|वे|उसने|उन्होंने|उसे|उन्हें|उनसे)(?!\w)",
    re.IGNORECASE,
)
SLIPS = 3  # words of another language in one statement
MOST_PARTS = 6  # statements of an explanation
SAID_BEFORE = 0.9  # so much of a statement's words in another one means that it says nothing new


async def generate(state: ChatState, deps: GraphDeps) -> dict:
    """Write the answer. After a failed check, write it again or only the statements that failed."""
    earlier = state["verification"]
    write = _repair if earlier and earlier["only_some"] else _write
    try:
        draft = await write(state, deps)
    except AppError:
        # The hadiths are found already, and they are worth more to the user than an error message.
        limit = deps.settings.max_regenerations
        return {"draft": [], "regeneration_count": limit, "notices": [*state["notices"], "busy"]}
    used = [hadith_id for s in draft for hadith_id in s["hadith_ids"]]
    update: dict = {
        "draft": _without_repeats(draft),
        "used_ids": list(dict.fromkeys(state["used_ids"] + used)),
        "regeneration_count": state["regeneration_count"] + bool(earlier),
    }
    if write is _repair and len(draft) < len(state["draft"]):
        update["notices"] = [*state["notices"], "partly_verified"]
    return update


def _without_repeats(statements: list[dict]) -> list[dict]:
    """Leave out a statement whose words and hadiths are all in a longer or an earlier one."""
    words = [set(re.findall(r"\w+", s["text"].casefold())) for s in statements]
    kept: list[int] = []
    for n in sorted(range(len(statements)), key=lambda n: -len(words[n])):
        if not any(
            len(words[n] & words[other]) >= SAID_BEFORE * len(words[n])
            and set(statements[n]["hadith_ids"]) <= set(statements[other]["hadith_ids"])
            for other in kept
        ):
            kept.append(n)
    return [statements[n] for n in sorted(kept)]


def about(state: ChatState) -> dict:
    """What the writer and the checker of an answer both need to know about the question."""
    return {
        "question": asked(state),
        "is_fatwa_question": is_ruling(state),
        "asked_to_explain": state["route"] == "exact_lookup",
        "particular_question": state["particular"],
        "topic_named": state["topic_named"],
    }


def _task(state: ChatState, particular: bool) -> str:
    """To answer, to explain a named hadith, or to say an answer again in another language."""
    if state["again"] == "translate":
        return "translate"
    return "explain" if state["route"] == "exact_lookup" and not particular else "generate"


async def _write(state: ChatState, deps: GraphDeps) -> list[dict]:
    hadiths = await asyncio.to_thread(deps.store.get_many, state["evidence_ids"])
    language = written_language(state["language"])
    data = about(state) | {
        "answer_language": LANGUAGE_NAMES[language],
        "hadiths": for_prompt(hadiths),
    }
    if state["again"]:
        data[state["again"]] = [
            {"text": s["text"], "hadith_ids": s["hadith_ids"]} for s in state["said_before"]
        ]
    if state["verification"]:
        data["previous_statements"] = [
            {"text": s["text"], "hadith_ids": s["hadith_ids"]} for s in state["draft"]
        ]
        data["feedback"] = state["verification"]["feedback"]
    try:
        task = _task(state, data["particular_question"])
        draft = await deps.llm.structured(task, data, Explanation if task == "explain" else Draft)
    except StructuredOutputError:
        return []  # verify rejects an empty draft
    texts = await _tidy([s.text for s in draft.statements], language, state, deps)
    written = [{"text": t, "hadith_ids": s.hadith_ids} for t, s in zip(texts, draft.statements, strict=True)]
    return _joined(written) if task == "explain" else written


def _joined(statements: list[dict]) -> list[dict]:
    """The same text in fewer statements.

    "He went to the Prophet" needs the statement before it, and that one may be left out later, so both become
    one. And every statement is checked, so many small ones of a long story take a long time, and NVIDIA refuses
    that many requests.
    """
    parts: list[dict] = []
    for statement in statements:
        alone = not parts or parts[-1]["hadith_ids"] != statement["hadith_ids"]
        if alone or not _GOES_ON.match(statement["text"]):
            parts.append(statement)
        else:
            parts[-1] = _both(parts[-1], statement)
    while len(parts) > MOST_PARTS:
        pairs = zip(parts, parts[1:], strict=False)
        lengths = {
            n: len(a["text"]) + len(b["text"]) for n, (a, b) in enumerate(pairs) if a["hadith_ids"] == b["hadith_ids"]
        }
        if not lengths:
            break
        n = min(lengths, key=lambda n: lengths[n])
        parts = [*parts[:n], _both(parts[n], parts[n + 1]), *parts[n + 2 :]]
    return parts


def _both(first: dict, second: dict) -> dict:
    return first | {"text": f"{first['text']} {second['text']}"}


async def _repair(state: ChatState, deps: GraphDeps) -> list[dict]:
    """Statements that passed stay as they are. One that cannot be corrected is left out."""
    draft = state["draft"]
    language = written_language(state["language"])
    failed = {n: s for n, s in enumerate(draft, start=1) if not s.get("checked")}
    supplied = state["evidence_ids"]
    cited = [i for s in failed.values() for i in s["hadith_ids"] if i in supplied]
    hadiths = await asyncio.to_thread(deps.store.get_many, cited or supplied)
    data = {
        "question": asked(state),
        "answer_language": LANGUAGE_NAMES[language],
        "statements": [
            {"statement": n, "text": s["text"], "hadith_ids": s["hadith_ids"], "problem": s["problem"]}
            for n, s in failed.items()
        ],
        "other_statements": [s["text"] for s in draft if s.get("checked")],
        "hadiths": for_prompt(hadiths),
    }
    try:
        result = await deps.llm.structured("repair", data, Repairs)
    except AppError:
        result = Repairs(statements=[])
    repaired = [s for s in result.statements if s.statement in failed]
    texts = await _tidy([s.text for s in repaired], language, state, deps)
    new = {
        s.statement: {"text": text, "hadith_ids": s.hadith_ids} for s, text in zip(repaired, texts, strict=True)
    }
    kept = {n: s for n, s in enumerate(draft, start=1) if s.get("checked")} | new
    return [kept[n] for n in sorted(kept)]


async def _tidy(texts: list[str], language: str, state: ChatState, deps: GraphDeps) -> list[str]:
    """The model's texts with the letters of their language, and Urdu words spelled as the hadiths spell them."""
    texts = [with_own_letters(_ended(text.strip(), language), language) for text in texts]
    texts = await _in_own_words(texts, language, state["question"], deps)
    if language != "ur":
        return texts
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    return [words.corrected(text) for text in texts]


def _ended(text: str, language: str) -> str:
    """Sometimes a statement ends with a comma, as if another one followed."""
    whole = text.rstrip(" ،,؛;")
    return whole if whole == text else whole + _FULL_STOP.get(language, ".")


async def _in_own_words(texts: list[str], language: str, question: str, deps: GraphDeps) -> list[str]:
    """Now and then a Hindi, Korean or English word slips into an Urdu sentence. The sentence is right apart
    from that, so only the word is replaced. The check of the whole statement comes afterwards."""
    found = {n: words for n, text in enumerate(texts) if (words := foreign_words(text, language, question))}
    # A text that is mostly in another language has to be written again.
    found = {n: words for n, words in found.items() if len(words) <= SLIPS}
    if not found:
        return texts
    own = await _spelled_in_hindi(found, deps) if language == "ur" else {}
    unknown = {n: rest for n, words in found.items() if (rest := [w for w in words if w not in own])}
    if unknown:
        data = {
            "language": LANGUAGE_NAMES[language],
            "statements": [{"text": texts[n], "words": words} for n, words in unknown.items()],
        }
        try:
            result = await deps.llm.structured("own_words", data, OwnWords)
        except AppError:
            result = OwnWords(words=[])  # the check will ask for the whole statement again
        given = {row.word: row.own.strip() for row in result.words if row.own.strip()}
        own |= {word: new for word, new in given.items() if not foreign_words(new, language)}
    return [_replaced(text, own, found[n]) if n in found else text for n, text in enumerate(texts)]


async def _spelled_in_hindi(found: dict[int, list[str]], deps: GraphDeps) -> dict[str, str]:
    """Urdu words with Hindi letters in them. They need no model if the hadiths have the word."""
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    spelled = {word: in_urdu_letters(word) for some in found.values() for word in some}
    return {w: new for w, new in spelled.items() if words.count(new, "ur") and not foreign_words(new, "ur")}


def _replaced(text: str, own: dict[str, str], words: list[str]) -> str:
    for word in sorted(words, key=len, reverse=True):
        text = text.replace(word, own.get(word, word))
    return text
