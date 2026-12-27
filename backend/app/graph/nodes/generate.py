import asyncio
import re

from app.errors import AppError
from app.graph.evidence import for_prompt
from app.graph.state import ChatState, GraphDeps, asked, is_ruling
from app.language import LANGUAGE_NAMES, with_own_letters, written_language
from app.llm.provider import StructuredOutputError
from app.llm.schemas import Draft, Explanation, Repairs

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
    update: dict = {
        "draft": _without_repeats(draft),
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
    return [
        {"text": await _tidy(s.text, language, deps), "hadith_ids": s.hadith_ids}
        for s in draft.statements
    ]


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
    new = {
        s.statement: {"text": await _tidy(s.text, language, deps), "hadith_ids": s.hadith_ids}
        for s in result.statements
        if s.statement in failed
    }
    kept = {n: s for n, s in enumerate(draft, start=1) if s.get("checked")} | new
    return [kept[n] for n in sorted(kept)]


async def _tidy(text: str, language: str, deps: GraphDeps) -> str:
    """The model's Urdu with Urdu letters, and words spelled as the hadiths spell them."""
    text = with_own_letters(text.strip(), language)
    if language != "ur":
        return text
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    return words.corrected(text)
