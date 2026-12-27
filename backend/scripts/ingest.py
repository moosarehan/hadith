"""Download the pinned dataset and build data/hadith.sqlite.

With --word-list only what is worked out from the texts of an existing database is built again.
"""

import argparse
import sqlite3

import _bootstrap  # noqa: F401

from app.config import get_settings
from app.corpus.download import download_all
from app.corpus.loader import WORD_LIST_SCHEMA, build_database
from app.corpus.pointers import mark_pointers
from app.corpus.word_list import build_word_list


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--word-list", action="store_true", help="only rebuild what is worked out from the texts")
    options = parser.parse_args()
    settings = get_settings()
    if options.word_list:
        db = sqlite3.connect(settings.hadith_db)
        with db:
            db.executescript(WORD_LIST_SCHEMA)
            words, cut = build_word_list(db)
            pointers = mark_pointers(db)
        db.close()
        print(f"{words} Urdu words, {cut} translations that end inside a word")
        print(f"{pointers} hadiths that only point at another one")
        return
    files = download_all(settings.hadith_data_dir, tuple(settings.enabled_collections))
    print(f"verified {len(files)} source files")
    raw_dir = settings.hadith_data_dir / "raw"
    counts = build_database(raw_dir, settings.hadith_db, settings.enabled_collections)
    for book, count in counts.items():
        print(f"{book}: {count} usable records (matches the expected count)")


if __name__ == "__main__":
    main()
