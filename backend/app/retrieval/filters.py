"""Search inputs shared by keyword and vector search."""

from dataclasses import dataclass

LANGS = ("ar", "en", "ur")


@dataclass(frozen=True)
class SearchQueries:
    """The same question in each language. Arabic falls back to Urdu for semantic search.

    `more` holds English searches for other sides of the same topic. `topic` is only the thing the
    question is about, in the order of LANGS, because the other words of a question can drown it.
    """

    en: str
    ur: str
    ar: str | None = None
    more: tuple[str, ...] = ()
    topic: tuple[str, ...] = ()

    def for_keywords(self, lang: str) -> str | None:
        return {"en": self.en, "ur": self.ur, "ar": self.ar}[lang]

    def for_vectors(self, lang: str) -> str:
        return {"en": self.en, "ur": self.ur, "ar": self.ar or self.ur}[lang]

    def topics(self) -> list[tuple[str, str]]:
        """(text, language) of the topic in every language that has one."""
        return [(text, lang) for text, lang in zip(self.topic, LANGS, strict=False) if text]


@dataclass(frozen=True)
class SearchFilters:
    collections: tuple[str, ...]
    books: tuple[tuple[str, int], ...] | None = None  # resolved chapters: (collection, number)
    authenticity: tuple[str, ...] | None = None
    excluded_ids: tuple[str, ...] = ()
