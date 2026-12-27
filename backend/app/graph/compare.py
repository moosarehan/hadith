"""Self-RAG steps 3 and 4 by the model: does every statement say what its hadiths say, and does it
help to answer the question? The statements are compared in small groups."""

import asyncio
from collections.abc import Sequence
from typing import NamedTuple

from app.db.hadith_store import Hadith
from app.errors import AppError
from app.graph.evidence import for_prompt
from app.language import detect_language
from app.llm.provider import Llm
from app.llm.schemas import StatementCheck, VerificationResult
from app.retrieval.words import Vocabulary

A_FEW_WORDS = 6
AT_ONCE = 3  # with more statements in one request the model overlooks more
UNCHECKED = "It could not be checked. Stay strictly within the cited hadiths."
_MEANING = {
    "condition_missing": "It leaves out a condition or limit of the hadith, so it is false as it stands.",
    "changed": "A speaker, person, action, thing, number or time in it is not the one in the hadith.",
    "not_stated": "The cited hadiths do not say this.",
}


class Comparison(NamedTuple):
    problem: str  # what the writer has to change; empty if there is nothing
    helps: bool = True


async def compare(
    statements: dict[int, dict], hadiths: Sequence[Hadith], about: dict, llm: Llm, words: Vocabulary
) -> dict[int, Comparison]:
    """The result for every numbered statement. One that the model leaves out counts as wrong.

    `about` tells what the user asked, see app.graph.nodes.generate.about.
    """
    numbers = list(statements)
    groups = [numbers[i : i + AT_ONCE] for i in range(0, len(numbers), AT_ONCE)]

    def row(n: int) -> dict:
        text, cites = statements[n]["text"], statements[n]["hadith_ids"]
        shown = {"statement": n, "text": text, "cites": cites}
        if detect_language(text) == "ur":  # code points at the words that need a second look
            shown["new_words"] = words.new_words(text, (h.text_ur for h in hadiths if h.hadith_id in cites))
        return shown

    async def one(group: list[int]) -> dict[int, Comparison]:
        cited = {hadith_id for n in group for hadith_id in statements[n]["hadith_ids"]}
        data = about | {
            "statements": [row(n) for n in group],
            "hadiths": for_prompt([h for h in hadiths if h.hadith_id in cited]),
        }
        try:
            result = await llm.structured("verify", data, VerificationResult)
        except AppError:
            return dict.fromkeys(group, Comparison(UNCHECKED))
        checks = {check.statement: check for check in result.checks}
        return {
            n: Comparison(_problem(checks[n]), checks[n].helps) if n in checks else Comparison(UNCHECKED)
            for n in group
        }

    return {n: found for part in await asyncio.gather(*map(one, groups)) for n, found in part.items()}


def _problem(check: StatementCheck) -> str:
    """The writer needs a sentence, but the model sometimes only repeats its verdict."""
    if check.verdict == "right":
        # The model reads over a slip that sounds right, but not when it looks at the word alone.
        # What the hadith has in its place is a word. A whole sentence there is only a remark.
        wrong = [w for w in check.new_words if not w.fits and len(w.hadith_has.split()) <= A_FEW_WORDS]
        return " ".join(f'"{w.word}" means "{w.english}", but the hadith says "{w.hadith_has}".' for w in wrong)
    text = check.correction.strip()
    return text if len(text.split()) > 3 else _MEANING[check.verdict]
