"""Search inputs shared by keyword and vector search."""

from dataclasses import dataclass

LANGS = ("ar", "en", "ur")


Search = list[tuple[str, str]]  # texts with their languages that all look for the same thing


@dataclass(frozen=True)
class SearchQueries:
    """The question in English and Urdu, and everything else that is searched for beside it.

    `asked` is the question as a Companion would have asked it, a whole sentence in each of LANGS: many hadiths
    begin with such a question, and a heap of search words does not find them. `topic` is only the thing the
    question is about, also in the order of LANGS, because the other words of a question can drown it. `more`
    holds a few words of other hadiths that could answer the question, in Arabic and in English. The
    translations of one hadith differ from book to book, but its Arabic words hardly do. `meaning` is the question
    as one plain English sentence, by which the found hadiths are put in order.
    """

    en: str
    ur: str
    asked: tuple[str, ...] = ()
    more: tuple[tuple[str, str], ...] = ()
    topic: tuple[str, ...] = ()
    meaning: str = ""

    def question(self) -> Search:
        return _filled((self.en, "en"), (self.ur, "ur"))

    def sides(self) -> list[Search]:
        """Searches of their own. Empty ones are left out."""
        topic, asked = (_filled(*zip(texts, LANGS, strict=False)) for texts in (self.topic, self.asked))
        known = [_filled((ar, "ar"), (en, "en")) for ar, en in self.more]
        return [search for search in (topic, asked, *known) if search]

    def twice(self, search: Search) -> bool:
        """What becomes of somebody stands in the hadiths under many words ("a flag for every betrayer"), so of
        this question more has to be looked at. For other questions that would only push out better hadiths."""
        texts = [text for text, _ in search]
        return texts == [text for text in self.asked if text] and "day of resurrection" in " ".join(texts).lower()


def _filled(*texts: tuple[str | None, str]) -> Search:
    return [(text, lang) for text, lang in texts if text]


@dataclass(frozen=True)
class SearchFilters:
    collections: tuple[str, ...]
    books: tuple[tuple[str, int], ...] | None = None  # resolved chapters: (collection, number)
    authenticity: tuple[str, ...] | None = None
    excluded_ids: tuple[str, ...] = ()
