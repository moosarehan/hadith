"""Pure helpers around hadith evidence. None of them can shorten a hadith."""

import re
from collections.abc import Collection, Mapping, Sequence
from itertools import zip_longest
from types import MappingProxyType
from typing import Any

from app.corpus.normalize import normalize
from app.db.hadith_store import Hadith
from app.retrieval.fusion import diversify

ANSWERS = ("direct", "relevant")  # the grades of hadiths that answer the question, the best first
FEW = 3  # with fewer of the best grade, those of the next grade are shown too


def refine_evidence(
    grades: Sequence[tuple[str, str]],
    groups: Sequence[Sequence[str]],
    word_counts: Mapping[str, int],
    max_evidence: int,
    word_budget: int,
    other_ids: Collection[str] = (),
    weak_ids: Collection[str] = (),
) -> list[str]:
    """Whole hadith in or whole hadith out. Returns ids only, so it cannot alter text.

    `weak_ids` are weak, disputed or ungraded. They come after the others that answer as directly, but
    a side of the topic for which only such reports were found keeps its turn. A hadith that only touches the
    question would lead away from a good answer, so it is used only if there is little else. The same report again
    is not something else: it is shown only if there are not even FEW different ones.
    """
    report = {hadith_id: number for number, group in enumerate(groups) for hadith_id in group}
    ranked: list[str] = []
    for wanted in (*ANSWERS, "partial"):
        if len({report.get(i, i) for i in ranked}) >= FEW:
            break
        ids = sorted((i for i, grade in grades if grade == wanted), key=lambda i: i in weak_ids)
        # The main search often finds one side of a topic many times. Taking turns with the
        # hadiths that only the extra searches found lets the other sides into the answer.
        main = [i for i in ids if i not in other_ids]
        other = [i for i in ids if i in other_ids]
        ranked += [i for pair in zip_longest(main, other) for i in pair if i is not None]
    chosen = diversify(ranked, [[i for i in group if i in ranked] for group in groups])
    different = len({report.get(i, i) for i in ranked})
    chosen = chosen[: min(max_evidence, different if different >= FEW else max_evidence)]
    while len(chosen) > 1 and sum(word_counts[i] for i in chosen) > word_budget:
        chosen.pop()
    return chosen


_POINTS = "This entry only says that the hadith {} was also narrated through another chain, or with these other words."


# "I and he who sponsors an orphan are like these two": the models took "these two sisters" for two women.
_TWO_FINGERS = re.compile("كهاتين")
_FINGERS = (
    'He showed two fingers of his hand next to each other. "These two" (also "these two sisters") are these two'
    " fingers, and it means: very close to each other."
)


# "Because", "for he ...", "for fear that", "so that", or "not he who ..., but he who ...", which explains by a contrast.
# A bare "for" says nothing in English.
_REASON_AR = re.compile(r"\b(?:[وف]?لان\w{0,3}|فان\w{0,3}|ذلك بان\w{0,3}|[وف]?ل?كي|كيلا|لكيلا|ليلا|لءلا|من اجل\w{0,3}|مخافه|خشيه|كراهيه)\b")
_CONTRAST = re.compile(r"\bليس\b.{1,200}\b(?:انما|ولكن|لكن|بل)\b", re.DOTALL)
_REASON_EN = re.compile(r"\b(?:because|since (?:he|she|it|they|you|the)|so that|lest|in order|due to|the reason|for fear|for (?:he|she|it|they|you|verily|indeed|by))\b", re.I)

# "Whoever visits a sick man, angels pray for him": they pray because he does it.
_CONDITION = re.compile(r"\b(?:whoever|whosoever|if (?:any|some)\w*|(?:he|anyone|the one|those) who|whose)\b", re.I)
# The translations say it in many ways ("he will not enter Paradise whose neighbour ..."), the Arabic nearly always with
# مَن. Only the vowel sign tells it from مِن (from).
_WHO_AR = re.compile("(?<![\u0600-\u06ff])(?:[وفل][\u064b-\u0652]*)?م\u064eن[\u064b-\u0652]*(?![\u0621-\u06ff])")
MOST_REASONS = 6
_AROUND = 12  # words behind the joining word that show the reason


def gives_reason(hadith: Hadith) -> bool:
    """Is there any word in it that joins a reason? Without one the writer tells the hadith again as its own reason."""
    return bool(reasons(hadith))


def reasons(hadith: Hadith) -> list[str]:
    """The places where the hadith may tell why. The writer overlooks them if it only hears that there are some."""
    arabic = normalize(hadith.text_ar or "", "ar")
    english = hadith.text_en or ""
    found = [(english, pattern.finditer(english)) for pattern in (_REASON_EN, _CONDITION)]
    found += [(arabic, pattern.finditer(arabic)) for pattern in (_REASON_AR, _CONTRAST)]
    found.append((hadith.text_ar or "", _WHO_AR.finditer(hadith.text_ar or "")))
    places = [" ".join(text[match.start() :].split()[:_AROUND]) for text, matches in found for match in matches]
    return list(dict.fromkeys(places))[:MOST_REASONS]


def gesture(hadith: Hadith) -> str | None:
    text = normalize(hadith.text_ar or "", "ar")
    shown = _TWO_FINGERS.search(text) and re.search("اصبع|سباب|وسط", text)
    return _FINGERS if shown else None


# "Had I not heard this, I would not have given it to you": the writer told that he did not give it.
_IF_NOT = re.compile(r"\b[وف]?لولا\b")
_WOULD = re.compile(r"\b(?:would|should|could|might)\b", re.IGNORECASE)
_CONTRARY = (
    'This hadith has a sentence with "if not" (لولا): "had it not been for A, B would have happened". It means that A is'
    " true, and that the contrary of B happened, because of A. \"Had I not heard this, I would not have given it to you\""
    ' means "I heard it, and therefore I gave it to you". "Were it not hard for them, I would have ordered it" means'
    ' "it is hard for them, and therefore I did not order it". Work out in this way what really happened, and tell that.'
)


def contrary(hadith: Hadith) -> str | None:
    """A hint for a sentence that is easily told the wrong way round."""
    text = normalize(hadith.text_ar or "", "ar")
    return _CONTRARY if _IF_NOT.search(text) and _WOULD.search(hadith.text_en or "") else None


def for_prompt(
    hadiths: Sequence[Hadith], elsewhere: Mapping[str, Sequence[str]] = MappingProxyType({})
) -> list[dict[str, Any]]:
    """Complete canonical texts for the LLM, without any grading information.

    `elsewhere` has other translations of the same saying, see HadithStore.same_saying.

    An English text that ends in the middle of a word is left out if another language has all of it.
    """
    return [
        {
            key: value
            for key, value in {
                "id": h.hadith_id,
                "note": _POINTS.format(h.points_to or "the one before it") if h.points_to is not None else None,
                "gesture": gesture(h),
                "if_not": contrary(h),
                "english": None if h.cut_translation and (h.text_ur or h.text_ar) else h.text_en,
                "urdu": h.text_ur,
                "arabic": h.text_ar,
                "elsewhere": list(elsewhere.get(h.hadith_id, ())),
            }.items()
            if value
        }
        for h in hadiths
    ]


def numbered(hadiths: Sequence[Hadith], start: int = 1) -> list[dict]:
    """The complete text in one language under a short number, to judge what a hadith is about.

    One language is enough for that, and Urdu and Arabic take several times as many tokens as English.
    """
    rows = []
    for number, texts in enumerate(for_prompt(hadiths), start=start):
        language = next((name for name in ("english", "urdu", "arabic") if name in texts), None)
        rows.append({"hadith": number} | ({language: texts[language]} if language else {}))
    return rows


def word_count(hadith: Hadith) -> int:
    texts = (hadith.text_en, hadith.text_ur, hadith.text_ar)
    return sum(len(text.split()) for text in texts if text)
