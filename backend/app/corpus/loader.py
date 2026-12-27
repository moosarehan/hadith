"""Read the raw JSON files and build hadith.sqlite."""

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from app.corpus.chunking import chunk_text
from app.corpus.citations import citation_label, muslim_citation
from app.corpus.download import source_url
from app.corpus.grades import classify_grade, compute_authenticity
from app.corpus.normalize import normalize
from app.corpus.pointers import mark_pointers
from app.corpus.word_list import build_word_list

FILE_LANGS = {"ar": "ara", "en": "eng", "ur": "urd"}
EXPECTED_COUNTS = {
    "bukhari": 7583,
    "muslim": 7481,
    "abudawud": 5274,
    "tirmidhi": 3989,
    "nasai": 5683,
    "ibnmajah": 4342,
}
MUSLIM_INTRODUCTION_LAST = 92

SCHEMA = """
CREATE TABLE hadiths (
  hadith_id TEXT PRIMARY KEY,
  collection TEXT NOT NULL,
  hadith_number TEXT NOT NULL,
  sort_key REAL NOT NULL,
  citation_base TEXT,
  citation_suffix TEXT,
  citation_label TEXT NOT NULL,
  book_number INTEGER,
  chapter_name TEXT,
  text_ar TEXT, text_en TEXT, text_ur TEXT,
  content_sha256 TEXT NOT NULL,
  authenticity TEXT NOT NULL,
  is_introduction INTEGER NOT NULL DEFAULT 0,
  source_url TEXT NOT NULL
);
CREATE INDEX idx_citation ON hadiths(collection, citation_base, citation_suffix);
-- Lets search filters run without reading the long text rows.
CREATE INDEX idx_filters ON hadiths(hadith_id, collection, book_number, authenticity, is_introduction);
CREATE TABLE grades (
  hadith_id TEXT NOT NULL REFERENCES hadiths(hadith_id),
  scholar TEXT NOT NULL,
  grade_raw TEXT NOT NULL,
  grade_class TEXT NOT NULL
);
CREATE INDEX idx_grades ON grades(hadith_id);
CREATE TABLE chunks (
  chunk_id TEXT PRIMARY KEY,
  hadith_id TEXT NOT NULL REFERENCES hadiths(hadith_id),
  lang TEXT NOT NULL,
  chunk_index INTEGER NOT NULL,
  search_text TEXT NOT NULL
);
CREATE INDEX idx_chunks_hadith ON chunks(hadith_id);
CREATE VIRTUAL TABLE fts_ar USING fts5(search_text, tokenize='unicode61');
CREATE VIRTUAL TABLE fts_ur USING fts5(search_text, tokenize='unicode61');
CREATE VIRTUAL TABLE fts_en USING fts5(search_text, tokenize='porter unicode61');
"""

# Filled by word_list.py and pointers.py from the texts in the table above.
WORD_LIST_SCHEMA = """
CREATE TABLE IF NOT EXISTS urdu_words (
  word TEXT PRIMARY KEY, hadiths INTEGER NOT NULL, meaning TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cut_translations (
  hadith_id TEXT PRIMARY KEY REFERENCES hadiths(hadith_id)
);
CREATE TABLE IF NOT EXISTS pointers (
  hadith_id TEXT PRIMARY KEY REFERENCES hadiths(hadith_id), points_to TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class HadithRecord:
    hadith_id: str
    collection: str
    hadith_number: str
    citation_base: str | None
    citation_suffix: str | None
    book_number: int | None
    chapter_name: str | None
    texts: dict[str, str | None]
    grades: list[tuple[str, str]]
    is_introduction: bool


def content_hash(text_ar: str | None, text_en: str | None, text_ur: str | None) -> str:
    payload = json.dumps([text_ar, text_en, text_ur], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_edition(raw_dir: Path, lang: str, book: str) -> dict:
    path = raw_dir / f"{FILE_LANGS[lang]}-{book}.json"
    # parse_float=str keeps decimal numbers such as 402.2 exactly as written.
    return json.loads(path.read_text(encoding="utf-8"), parse_float=str)


def join_records(book: str, editions: dict[str, dict]) -> Iterator[HadithRecord]:
    """Join the three languages on hadithnumber."""
    by_lang = {
        lang: {str(item["hadithnumber"]): item for item in edition["hadiths"]}
        for lang, edition in editions.items()
    }
    numbers = sorted(set().union(*by_lang.values()), key=float)
    for number in numbers:
        if book == "muslim" and number == "0":
            continue  # a book heading in the Urdu file
        items = {lang: rows[number] for lang, rows in by_lang.items() if number in rows}
        texts = {lang: _text_or_none(items.get(lang)) for lang in FILE_LANGS}
        if any(texts.values()):
            yield _build_record(book, number, items, texts, editions["en"]["metadata"]["sections"])


def _text_or_none(item: dict | None) -> str | None:
    return item["text"] if item and item["text"].strip() else None


def _build_record(
    book: str, number: str, items: dict[str, dict], texts: dict[str, str | None], sections: dict
) -> HadithRecord:
    main = items.get("en") or next(iter(items.values()))
    book_number = main["reference"]["book"]
    is_introduction = book == "muslim" and float(number) <= MUSLIM_INTRODUCTION_LAST
    chapter = sections.get(str(book_number)) or None
    if book == "muslim" and book_number == 0 and not is_introduction:
        # These records are unmapped in the source; book 0 is named "Introduction" there.
        book_number, chapter = None, None
    base, suffix = (number, None)
    if book == "muslim":
        base, suffix = muslim_citation(main.get("arabicnumber"))
    grades = [(grade["name"], grade["grade"]) for grade in main.get("grades") or []]
    return HadithRecord(
        hadith_id=f"{book}:{number}",
        collection=book,
        hadith_number=number,
        citation_base=base,
        citation_suffix=suffix,
        book_number=book_number,
        chapter_name=chapter,
        texts=texts,
        grades=grades,
        is_introduction=is_introduction,
    )


def insert_record(db: sqlite3.Connection, record: HadithRecord) -> None:
    classes = [classify_grade(raw) for _, raw in record.grades]
    texts = record.texts
    db.execute(
        "INSERT INTO hadiths VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            record.hadith_id,
            record.collection,
            record.hadith_number,
            float(record.hadith_number),
            record.citation_base,
            record.citation_suffix,
            citation_label(
                record.collection,
                record.citation_base,
                record.citation_suffix,
                record.hadith_number,
            ),
            record.book_number,
            record.chapter_name,
            texts["ar"],
            texts["en"],
            texts["ur"],
            content_hash(texts["ar"], texts["en"], texts["ur"]),
            compute_authenticity(record.collection, record.is_introduction, classes),
            int(record.is_introduction),
            source_url("eng", record.collection),
        ),
    )
    db.executemany(
        "INSERT INTO grades VALUES (?,?,?,?)",
        [
            (record.hadith_id, scholar, raw, grade_class)
            for (scholar, raw), grade_class in zip(record.grades, classes, strict=True)
        ],
    )
    for lang, text in texts.items():
        if text:
            _insert_chunks(db, record.hadith_id, lang, text)


def _insert_chunks(db: sqlite3.Connection, hadith_id: str, lang: str, text: str) -> None:
    for index, chunk in enumerate(chunk_text(text)):
        search_text = normalize(chunk, lang)
        if not search_text:
            continue
        chunk_id = f"{hadith_id}:{lang}:{index}"
        row_id = db.execute(
            "INSERT INTO chunks VALUES (?,?,?,?,?)",
            (chunk_id, hadith_id, lang, index, search_text),
        ).lastrowid
        # Sharing the rowid keeps the join fast. lang is our own constant, never user input.
        db.execute(
            f"INSERT INTO fts_{lang}(rowid, search_text) VALUES (?,?)", (row_id, search_text)
        )


def build_database(raw_dir: Path, target: Path, books: list[str]) -> dict[str, int]:
    """Build into a temporary file and replace the database only if every count matches."""
    temporary = target.with_suffix(".building")
    temporary.unlink(missing_ok=True)
    counts: dict[str, int] = {}
    db = sqlite3.connect(temporary)
    # Safe without a journal: a failed build is thrown away, never opened.
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;")
    try:
        db.executescript(SCHEMA + WORD_LIST_SCHEMA)
        for book in books:
            editions = {lang: read_edition(raw_dir, lang, book) for lang in FILE_LANGS}
            records = list(join_records(book, editions))
            if len(records) != EXPECTED_COUNTS[book]:
                raise RuntimeError(
                    f"{book}: expected {EXPECTED_COUNTS[book]} usable records, got {len(records)}"
                )
            for record in records:
                insert_record(db, record)
            counts[book] = len(records)
        build_word_list(db)
        mark_pointers(db)
        db.commit()
    finally:
        db.close()
    temporary.replace(target)
    return counts
