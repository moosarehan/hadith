"""Pure helpers around hadith evidence. None of them can shorten a hadith."""

from collections.abc import Collection, Mapping, Sequence
from itertools import zip_longest

from app.db.hadith_store import Hadith
from app.retrieval.fusion import diversify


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
    a side of the topic for which only such reports were found keeps its turn.
    """
    ranked = []
    for wanted in ("relevant", "partial"):
        ids = sorted((i for i, grade in grades if grade == wanted), key=lambda i: i in weak_ids)
        # The main search often finds one side of a topic many times. Taking turns with the
        # hadiths that only the extra searches found lets the other sides into the answer.
        main = [i for i in ids if i not in other_ids]
        other = [i for i in ids if i in other_ids]
        ranked += [i for pair in zip_longest(main, other) for i in pair if i is not None]
    chosen = diversify(ranked, groups)[:max_evidence]
    while len(chosen) > 1 and sum(word_counts[i] for i in chosen) > word_budget:
        chosen.pop()
    return chosen


def for_prompt(hadiths: Sequence[Hadith]) -> list[dict[str, str]]:
    """Complete canonical texts for the LLM, without any grading information.

    An English text that ends in the middle of a word is left out if another language has all of it.
    """
    return [
        {
            key: value
            for key, value in {
                "id": h.hadith_id,
                "english": None if h.cut_translation and (h.text_ur or h.text_ar) else h.text_en,
                "urdu": h.text_ur,
                "arabic": h.text_ar,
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
