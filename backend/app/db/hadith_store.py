"""Read-only access to canonical hadith records."""

import logging
import math
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations, pairwise
from pathlib import Path

from app.corpus.citations import Reference
from app.corpus.grades import is_not_prophetic
from app.corpus.loader import content_hash
from app.corpus.normalize import normalize
from app.db.warm import read_ahead
from app.retrieval.words import Vocabulary

logger = logging.getLogger(__name__)
_QUOTED = re.compile(r"""["“«]([^"”»]{8,}?)["”»]""")
SAID_PAIRS = 24  # so many pairs of words tell which saying it is
USUAL_PAIR = 60  # hadiths; a pair in more of them tells nothing
SHORT_REPORT = 60  # words
# Two sayings of about one length are the same if so much of what is rare in the shorter one stands in the other.
SAME_WORDS, ENOUGH_WORDS = 0.45, 20.0


class IntegrityError(RuntimeError):
    """Stored text no longer matches its recorded hash."""


@dataclass(frozen=True)
class Grade:
    scholar: str
    grade_raw: str
    grade_class: str

    @property
    def not_prophetic(self) -> bool:
        return is_not_prophetic(self.grade_raw)


@dataclass(frozen=True)
class Hadith:
    hadith_id: str
    collection: str
    citation_label: str
    chapter_name: str | None
    text_ar: str | None
    text_en: str | None
    text_ur: str | None
    authenticity: str
    is_introduction: bool
    grades: tuple[Grade, ...]
    cut_translation: bool = False  # the source's English text ends in the middle of a word
    points_to: str | None = None  # it only says that this hadith was narrated another way; "" if unknown


def _said(hadith: Hadith) -> list[tuple[str, str]]:
    """The pairs of Arabic words inside quotation marks, so without the narrators."""
    said = [normalize(words, "ar").split() for words in _QUOTED.findall(hadith.text_ar or "")]
    return list(dict.fromkeys(pair for words in said for pair in pairwise(words)))


def _said_words(hadith: Hadith) -> set[str]:
    """The same words one by one, without an "and" or "so" in front: another narrator tells them in another order."""
    words = {word for pair in _said(hadith) for word in pair}
    return {word[1:] if len(word) > 4 and word[0] in "وف" else word for word in words}


class HadithStore:
    """Each thread gets its own read-only connection, so searches can run in parallel."""

    def __init__(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing; run scripts/ingest.py first")
        with sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True) as db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master")}
        if not {"urdu_words", "cut_translations", "pointers"} <= tables:
            raise RuntimeError(f"{path} has no word list; run scripts/ingest.py --word-list")
        self._path = path
        self._uri = f"{path.resolve().as_uri()}?mode=ro"
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self._lock = threading.Lock()

    def connection(self) -> sqlite3.Connection:
        db = getattr(self._local, "db", None)
        if db is None:
            db = sqlite3.connect(self._uri, uri=True, check_same_thread=False)
            db.row_factory = sqlite3.Row
            self._local.db = db
            with self._lock:
                self._connections.append(db)
        return db

    @cached_property
    def vocabulary(self) -> Vocabulary:
        return Vocabulary.load(self.connection())

    @cached_property
    def pointers(self) -> dict[str, str]:
        """Hadiths that only point at another one, and that hadith or "" if it is unknown."""
        return dict(tuple(row) for row in self.connection().execute("SELECT hadith_id, points_to FROM pointers"))

    def warm_up(self) -> None:
        """Read the file once so the first user does not wait for a slow disk."""
        read_ahead(self._path)
        _ = self.vocabulary, self.pointers

    def close(self) -> None:
        with self._lock:
            for db in self._connections:
                db.close()
            self._connections.clear()

    def get_many(self, hadith_ids: Sequence[str]) -> list[Hadith]:
        """The only way hadith text leaves the database. Order follows the input."""
        ids = list(dict.fromkeys(hadith_ids))
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        db = self.connection()
        rows = db.execute(f"SELECT * FROM hadiths WHERE hadith_id IN ({marks})", ids).fetchall()
        grades: dict[str, list[Grade]] = {}
        for row in db.execute(
            f"SELECT * FROM grades WHERE hadith_id IN ({marks}) ORDER BY rowid", ids
        ):
            grade = Grade(row["scholar"], row["grade_raw"], row["grade_class"])
            grades.setdefault(row["hadith_id"], []).append(grade)
        cut = db.execute(f"SELECT hadith_id FROM cut_translations WHERE hadith_id IN ({marks})", ids)
        cut_ids = {row["hadith_id"] for row in cut}
        found = {
            row["hadith_id"]: _to_hadith(row, grades.get(row["hadith_id"], []), cut_ids, self.pointers)
            for row in rows
        }
        return [found[hadith_id] for hadith_id in ids if hadith_id in found]

    def same_saying(self, hadith: Hadith) -> list[str]:
        """How other books put the same words of the Prophet ﷺ into English: whole hadiths, the shortest first.

        One translator writes "more right to be taken care of", and others "more right to property that is near".
        Reports are compared by the pairs of Arabic words inside quotation marks, not by their narrators.
        """
        pairs = [f'"{a} {b}"' for a, b in _said(hadith)][:SAID_PAIRS]
        shared: Counter[str] = Counter()
        for pair in pairs:
            rows = self.connection().execute(
                "SELECT DISTINCT c.hadith_id FROM fts_ar JOIN chunks c ON c.rowid = fts_ar.rowid"
                " WHERE fts_ar MATCH ? LIMIT ?",
                (pair, USUAL_PAIR + 1),
            ).fetchall()
            if len(rows) <= USUAL_PAIR:  # otherwise it only says something like "the Messenger of Allah"
                shared.update(row["hadith_id"] for row in rows)
        same = [i for i, count in shared.items() if 2 * count >= len(pairs) and i != hadith.hadith_id]
        texts = {h.text_en for h in self.get_many(same) if h.text_en and h.hadith_id not in self.pointers}
        short = [text for text in texts - {hadith.text_en} if len(text.split()) <= SHORT_REPORT]
        return sorted(short, key=lambda text: (len(text.split()), text))[:2]

    def containing(self, hadith_ids: Sequence[str]) -> dict[str, set[str]]:
        """Hadiths of which one has the saying of the other, perhaps in a long sermon or with a story around it."""
        said = {h.hadith_id: set(_said(h)) for h in self.get_many(hadith_ids)}
        same: dict[str, set[str]] = {}
        for one, other in combinations(said, 2):
            shared, shorter = len(said[one] & said[other]), min(len(said[one]), len(said[other]))
            if shorter >= 5 and shared >= 0.6 * shorter or shared >= 10 and shared >= 0.35 * shorter:
                same.setdefault(one, set()).add(other)
                same.setdefault(other, set()).add(one)
        return same

    def retold(self, hadith_ids: Sequence[str]) -> dict[str, set[str]]:
        """Hadiths that say the same with other words between or in another order.

        "Do not hate, do not envy one another, be brothers" and "do not envy, do not turn away, do not hate one
        another, be brothers" have few pairs of words in common, but nearly all words that are rare elsewhere.
        """
        said = {h.hadith_id: _said_words(h) for h in self.get_many(hadith_ids)}
        weight = self._rareness(set().union(*said.values()))
        same: dict[str, set[str]] = {}
        for one, other in combinations(said, 2):
            shorter, longer = sorted((said[one], said[other]), key=len)
            if len(longer) > 2 * len(shorter):
                continue  # a sermon has many sides, and only one of them is this saying
            shared = sum(weight[word] for word in shorter & longer)
            if shared >= ENOUGH_WORDS and shared >= SAME_WORDS * sum(weight[word] for word in shorter):
                same.setdefault(one, set()).add(other)
                same.setdefault(other, set()).add(one)
        return same

    def _rareness(self, words: Collection[str]) -> dict[str, float]:
        """High for a word that few hadiths have, near 0 for one that most have."""
        db = self.connection()
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.arabic_words USING fts5vocab(main, fts_ar, row)")
        total = db.execute("SELECT COUNT(*) FROM hadiths").fetchone()[0]
        found: dict[str, float] = {}
        for word in words:
            row = db.execute(
                "SELECT SUM(doc) FROM temp.arabic_words WHERE term IN (?, ?, ?)", (word, f"و{word}", f"ف{word}")
            ).fetchone()
            found[word] = max(0.0, math.log(total / (1 + (row[0] or 0))))
        return found

    def translated_elsewhere(self, hadiths: Sequence[Hadith]) -> dict[str, list[str]]:
        return {hadith.hadith_id: self.same_saying(hadith) for hadith in hadiths}

    def authenticity(self, hadith_ids: Sequence[str]) -> dict[str, str]:
        """From an index alone, since reading many whole hadiths takes seconds on a slow disk."""
        marks = ",".join("?" * len(hadith_ids))
        rows = self.connection().execute(
            f"SELECT hadith_id, authenticity FROM hadiths INDEXED BY idx_filters WHERE hadith_id IN ({marks})",
            list(hadith_ids),
        )
        return {row["hadith_id"]: row["authenticity"] for row in rows}

    def find_ids(self, reference: Reference) -> list[str]:
        """Exact lookup. Without a letter, a Muslim number returns every variant."""
        query = "SELECT hadith_id FROM hadiths WHERE collection = ? AND citation_base = ?"
        values: list[str] = [reference.collection, reference.base]
        if reference.suffix:
            query += " AND citation_suffix = ?"
            values.append(reference.suffix)
        rows = self.connection().execute(f"{query} ORDER BY sort_key", values)
        return [row["hadith_id"] for row in rows]

    def collection_counts(self) -> dict[str, int]:
        rows = self.connection().execute(
            "SELECT collection, COUNT(*) AS total FROM hadiths GROUP BY collection"
        )
        return {row["collection"]: row["total"] for row in rows}

    def chunk_count(self, collections: Sequence[str]) -> int:
        marks = ",".join("?" * len(collections))
        row = self.connection().execute(
            "SELECT COUNT(*) FROM chunks JOIN hadiths USING (hadith_id)"
            f" WHERE collection IN ({marks})",
            list(collections),
        )
        return row.fetchone()[0]

    def search_chunks(self, hadith_ids: Sequence[str], lang: str | None = None) -> list[tuple[str, str]]:
        """(hadith_id, search_text) in the given id order. For ranking only, never displayed."""
        marks = ",".join("?" * len(hadith_ids))
        rows = self.connection().execute(
            f"SELECT hadith_id, lang, search_text FROM chunks WHERE hadith_id IN ({marks})"
            " ORDER BY CASE lang WHEN 'en' THEN 0 WHEN 'ar' THEN 1 ELSE 2 END, chunk_index",
            list(hadith_ids),
        )
        by_id: dict[str, list[sqlite3.Row]] = {}
        for row in rows:
            by_id.setdefault(row["hadith_id"], []).append(row)
        return [
            (hadith_id, row["search_text"])
            for hadith_id in hadith_ids
            for row in by_id.get(hadith_id, [])
            if lang in (None, row["lang"])
        ]

    def comparison_texts(self, hadith_ids: Sequence[str]) -> dict[str, str]:
        """The whole Arabic search copy, or another language without one. Only to compare.

        Every book has its own translator, so the same report looks different in English.
        """
        marks = ",".join("?" * len(hadith_ids))
        rows = self.connection().execute(
            f"SELECT hadith_id, lang, search_text FROM chunks WHERE hadith_id IN ({marks})"
            " ORDER BY CASE lang WHEN 'ar' THEN 0 WHEN 'en' THEN 1 ELSE 2 END, chunk_index",
            list(hadith_ids),
        )
        parts: dict[str, tuple[str, list[str]]] = {}
        for row in rows:
            lang, texts = parts.setdefault(row["hadith_id"], (row["lang"], []))
            if row["lang"] == lang:
                texts.append(row["search_text"])
        return {i: " ".join(parts[i][1]) if i in parts else "" for i in hadith_ids}

    def find_books(self, chapter: str, collections: Sequence[str]) -> list[tuple[str, int]]:
        """Resolve a chapter name to (collection, book number) pairs."""
        marks = ",".join("?" * len(collections))
        rows = self.connection().execute(
            "SELECT DISTINCT collection, book_number FROM hadiths"
            f" WHERE collection IN ({marks}) AND instr(lower(chapter_name), lower(?)) > 0",
            [*collections, chapter.strip()],
        )
        return [(row["collection"], row["book_number"]) for row in rows]


def _to_hadith(
    row: sqlite3.Row, grades: list[Grade], cut_ids: set[str], pointers: dict[str, str]
) -> Hadith:
    if content_hash(row["text_ar"], row["text_en"], row["text_ur"]) != row["content_sha256"]:
        logger.error("content hash mismatch for %s", row["hadith_id"])
        raise IntegrityError(row["hadith_id"])
    return Hadith(
        hadith_id=row["hadith_id"],
        collection=row["collection"],
        citation_label=row["citation_label"],
        chapter_name=row["chapter_name"],
        text_ar=row["text_ar"],
        text_en=row["text_en"],
        text_ur=row["text_ur"],
        authenticity=row["authenticity"],
        is_introduction=bool(row["is_introduction"]),
        grades=tuple(grades),
        cut_translation=row["hadith_id"] in cut_ids,
        points_to=pointers.get(row["hadith_id"]),
    )
