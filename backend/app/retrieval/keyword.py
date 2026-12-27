"""BM25 search over the FTS5 tables."""

import re

from app.corpus.normalize import normalize
from app.db.hadith_store import HadithStore
from app.retrieval.filters import LANGS, SearchFilters
from app.retrieval.fusion import collapse
from app.retrieval.words import RARE

MAX_TERMS = 40
RARE_ENGLISH = 30  # passages
COMMON = 6000  # a word in more passages, such as "the Messenger" or "in", only slows the search down
_CHUNKS_PER_HADITH = 3
_ENGLISH_STOPWORDS = frozenset(
    "a about an and are as at be by did do does for from had has have hadith hadiths how i in is"
    " it me of on or say says tell that the their there they this to was what when where which"
    " who why will with you he she him his her they them said say saying and".split()
)


def match_expression(query: str, lang: str, store: HadithStore | None = None) -> str | None:
    """Quote every term, so FTS5 operators in user input are only ever plain words.

    The index holds words as they are written. With `store`, a term that hardly any hadith contains
    is searched in its other forms too; for the others they would only blur the search.
    """
    terms = list(dict.fromkeys(re.findall(r"\w+", normalize(query, lang))))
    if lang == "en":
        terms = [term for term in terms if term not in _ENGLISH_STOPWORDS] or terms
        terms += [word.replace("-", "") for word in re.findall(r"\w+-\w+", query.lower())]
    elif store:
        terms = [term for term in terms if store.vocabulary.count(term, lang) <= COMMON] or terms
    terms = terms[:MAX_TERMS]
    if store:
        terms = [form for term in terms for form in (term, *_other_forms(term, lang, store))]
    return " OR ".join(f'"{term}"' for term in dict.fromkeys(terms)) or None


def _other_forms(term: str, lang: str, store: HadithStore) -> list[str]:
    if lang != "en":  # Arabic writes "the" and "and" as part of the word
        words = store.vocabulary
        return words.forms(term, lang) if words.count(term, lang) < RARE else []
    # Translators write "backbiting", "back-biting" and "back biting". Two words in quotes are found
    # side by side only, so a split that makes no sense finds nothing.
    if not 8 <= len(term) <= 20:
        return []
    found = store.connection().execute(
        "SELECT 1 FROM fts_en WHERE fts_en MATCH ? LIMIT ?", (f'"{term}"', RARE_ENGLISH)
    )
    if len(found.fetchall()) == RARE_ENGLISH:
        return []
    return [f"{term[:n]} {term[n:]}" for n in range(3, len(term) - 2)]


def _filter_sql(filters: SearchFilters) -> tuple[str, list[object]]:
    def marks(values: tuple) -> str:
        return ",".join("?" * len(values))

    clauses = ["h.is_introduction = 0", "h.authenticity <> 'mawdu'"]
    clauses.append(f"h.collection IN ({marks(filters.collections)})")
    values: list[object] = [*filters.collections]
    if filters.books is not None:
        pairs = " OR ".join("(h.collection = ? AND h.book_number = ?)" for _ in filters.books)
        clauses.append(f"({pairs or '0'})")
        values += [part for pair in filters.books for part in pair]
    if filters.authenticity:
        clauses.append(f"h.authenticity IN ({marks(filters.authenticity)})")
        values += filters.authenticity
    if filters.excluded_ids:
        clauses.append(f"h.hadith_id NOT IN ({marks(filters.excluded_ids)})")
        values += filters.excluded_ids
    return " AND ".join(clauses), values


def keyword_search(
    store: HadithStore, query: str, lang: str, filters: SearchFilters, limit: int
) -> list[str]:
    """Best hadith ids for one language. In FTS5 a lower bm25() is better."""
    if lang not in LANGS:
        raise ValueError(lang)
    expression = match_expression(query, lang, store)
    if expression is None or not filters.collections:
        return []
    where, values = _filter_sql(filters)
    table = f"fts_{lang}"
    # Only our own table names and "?" marks are formatted in; every value is bound.
    rows = store.connection().execute(
        f"SELECT h.hadith_id FROM {table}"
        f" JOIN chunks c ON c.rowid = {table}.rowid"
        f" JOIN hadiths h INDEXED BY idx_filters ON h.hadith_id = c.hadith_id"
        f" WHERE {table} MATCH ? AND {where}"
        f" ORDER BY bm25({table}), h.hadith_id LIMIT ?",
        [expression, *values, limit * _CHUNKS_PER_HADITH],
    )
    return collapse((row["hadith_id"] for row in rows), limit)
