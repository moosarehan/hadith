"""Read-only access to canonical hadith records."""

import logging
import sqlite3
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from app.corpus.citations import Reference
from app.corpus.grades import is_not_prophetic
from app.corpus.loader import content_hash
from app.db.warm import read_ahead
from app.retrieval.words import Vocabulary

logger = logging.getLogger(__name__)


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

    def search_chunks(self, hadith_ids: Sequence[str]) -> list[tuple[str, str]]:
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
