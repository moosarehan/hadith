"""Self-RAG steps 3 and 4 by the model: does every statement say what its hadiths say, and does it
help to answer the question? The statements are compared in small groups."""

import asyncio
import re
from collections.abc import Sequence
from typing import NamedTuple

from app.db.hadith_store import Hadith, HadithStore
from app.errors import AppError
from app.graph.evidence import for_prompt
from app.language import detect_language
from app.llm.provider import Llm
from app.llm.schemas import Objections, StatementCheck, VerificationResult
from app.retrieval.words import JOINING_WORDS

A_FEW_WORDS = 6
AT_ONCE = 3  # with more statements in one request the model overlooks more
LONGEST_DOUBT = 30.0  # seconds
TRIES, NEXT_TRY = 3, 4.0  # seconds in between; by then a model that refused may answer again
UNCHECKED = "It could not be checked. Stay strictly within the cited hadiths."
# The hadith has nothing in the place of the word, so it is no slip for another one. The verdict judges additions.
_NOTHING = re.compile(r"\W*(?:no (?:such |other )?(?:word|mention|equivalent)|nothing|none|not (?:said|mentioned|stated|there|in)|n/?a\b|$)", re.I)
_MEANING = {
    "condition_missing": "It leaves out a condition or limit of the hadith, so it is false as it stands.",
    "changed": "A speaker, person, action, thing, number or time in it is not the one in the hadith.",
    "not_stated": "The cited hadiths do not say this.",
}


class Comparison(NamedTuple):
    problem: str  # what the writer has to change; empty if there is nothing
    helps: bool = True


async def compare(
    statements: dict[int, dict], hadiths: Sequence[Hadith], about: dict, llm: Llm, store: HadithStore
) -> dict[int, Comparison]:
    """The result for every numbered statement. One that the model leaves out counts as wrong.

    `about` tells what the user asked, see app.graph.nodes.generate.about.
    """
    numbers = list(statements)
    groups = [numbers[i : i + AT_ONCE] for i in range(0, len(numbers), AT_ONCE)]
    requests = await asyncio.to_thread(lambda: [_request(statements, group, hadiths, about, store) for group in groups])

    async def one(group: list[int], data: dict) -> dict[int, Comparison]:
        try:
            result = await llm.structured("verify", data, VerificationResult)
        except AppError:
            return dict.fromkeys(group, Comparison(UNCHECKED))
        checks = {check.statement: check for check in result.checks}
        return {
            n: Comparison(_problem(checks[n]), checks[n].helps) if n in checks else Comparison(UNCHECKED)
            for n in group
        }

    return {n: found for part in await asyncio.gather(*map(one, groups, requests)) for n, found in part.items()}


async def acquitted(
    statements: dict[int, dict], objections: dict[int, str], hadiths: Sequence[Hadith], about: dict, llm: Llm,
    store: HadithStore,
) -> set[int]:
    """Those of the rejected statements whose objection is false.

    A checking model also rejects about one right statement in twenty, and with it the reader may lose the note
    on the very hadith that answers the question. Another model that sees the objection can tell: a real slip is
    then pointed out to it, so it does not overlook it.
    """
    if not statements:
        return set()

    def ask() -> dict:
        data = _request(statements, list(statements), hadiths, about, store)
        return data | {"statements": [s | {"objection": objections[s["statement"]]} for s in data["statements"]]}

    try:
        async with asyncio.timeout(LONGEST_DOUBT):
            data = await asyncio.to_thread(ask)
            for tries in range(TRIES, 0, -1):  # one refusal must not cost the reader a right note
                try:
                    result = await llm.structured("judge_objections", data, Objections)
                    break
                except AppError:
                    if tries == 1:
                        raise
                await asyncio.sleep(NEXT_TRY)
    except (AppError, TimeoutError):
        return set()  # nobody has cleared them, so they stay out
    return {row.statement for row in result.objections if row.verdict == "false_objection"} & set(statements)


def _request(
    statements: dict[int, dict], group: Sequence[int], hadiths: Sequence[Hadith], about: dict, store: HadithStore
) -> dict:
    """What a checking model sees of these statements and of the hadiths that they cite."""
    words = store.vocabulary

    def row(n: int) -> dict:
        text, cites = statements[n]["text"], statements[n]["hadith_ids"]
        shown = {"statement": n, "text": text, "cites": cites}
        if detect_language(text) == "ur":  # code points at the words that need a second look
            shown["new_words"] = words.new_words(text, (h.text_ur for h in hadiths if h.hadith_id in cites))
        # Without them the checker took "whoever is good to his parents can enter Paradise" for an addition to
        # "they are your Paradise and your Hell".
        if pictures := statements[n].get("pictures"):
            shown["pictures"] = pictures
        return shown

    cited = {hadith_id for n in group for hadith_id in statements[n]["hadith_ids"]}
    shown = [h for h in hadiths if h.hadith_id in cited]
    return about | {
        "statements": [row(n) for n in group],
        "hadiths": for_prompt(shown, store.translated_elsewhere(shown)),
    }


def _problem(check: StatementCheck) -> str:
    """The writer needs a sentence, but the model sometimes only repeats its verdict."""
    if check.verdict == "right":
        # The model reads over a slip that sounds right, but not when it looks at the word alone.
        # What the hadith has in its place is a word. A whole sentence there is only a remark.
        wrong = [
            w for w in check.new_words
            if not w.fits and len(w.hadith_has.split()) <= A_FEW_WORDS and w.word not in JOINING_WORDS
            and not _NOTHING.match(w.hadith_has)
        ]  # fmt: skip
        return " ".join(f'"{w.word}" means "{w.english}", but the hadith says "{w.hadith_has}".' for w in wrong)
    text = check.correction.strip()
    return text if len(text.split()) > 3 else _MEANING[check.verdict]
