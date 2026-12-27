import json
from pathlib import Path

import pytest

from app.corpus.loader import SCHEMA, WORD_LIST_SCHEMA, insert_record, join_records
from app.corpus.pointers import mark_pointers
from app.corpus.word_list import build_word_list
from app.db.hadith_store import HadithStore

ROOT = Path(__file__).resolve().parent.parent
LONG_TEXT = " ".join(f"Sentence {n} speaks about fasting and travel." for n in range(1500))


def _item(number, en=None, ur=None, ar=None, arabic=None, grades=(), book=1):
    base = {
        "hadithnumber": number,
        "arabicnumber": arabic if arabic is not None else number,
        "grades": [{"name": name, "grade": grade} for name, grade in grades],
        "reference": {"book": book, "hadith": 1},
    }
    return {"en": en, "ur": ur, "ar": ar}, base


CORPUS = {
    "bukhari": [
        _item(1, "Actions are judged by intentions.", "اعمال کا دارومدار نیتوں پر ہے۔", "إنما الأعمال بالنيات"),
        _item(2, "Patience is at the first stroke of a calamity.", "صبر تو صدمے کے شروع میں ہے۔", "إنما الصبر عند الصدمة الأولى"),
        _item(3, "Whoever remains patient, Allah will make him patient.", None, "ومن يتصبر يصبره الله"),
        _item(4, LONG_TEXT),
        _item("402.2", "A decimal numbered report about the qibla."),
        _item(6, "", "", ""),
        _item(7, "Kindness to parents is among the best deeds.", "والدین کے ساتھ حسن سلوک", "بر الوالدين"),
    ],
    "muslim": [
        _item(1, "Introduction words about patience and narrators.", book=0),
        _item(128, "An unmapped report about prayer.", book=0),
        _item(2564, "A report about cooking broth for neighbours.", arabic="1000.01"),
        _item(6541, "Do not envy one another.", "حسد نہ کرو", "لا تحاسدوا", arabic="2564.01", book=2),
        _item(6542, "Do not envy one another, second wording.", arabic="2564.02", book=2),
        _item(6543, "Allah looks at your hearts and deeds.", arabic="2564.03", book=2),
    ],
    "abudawud": [
        _item(1, "A sound report about cleanliness.", grades=[("Al-Albani", "Hasan Sahih")]),
        _item(2, "A weak report about patience.", grades=[("Al-Albani", "Very Daif")]),
        _item(3, "A disputed report about patience.", grades=[("Al-Albani", "Daif Isnaad"), ("Zubair Ali Zai", "Isnaad Hasan")]),
        _item(4, "A fabricated report about patience.", grades=[("Al-Albani", "Mawdu"), ("Shuaib Al Arnaut", "Daif")]),
        _item(5, "A companion saying about patience.", grades=[("Al-Albani", "Sahih Maqtu")]),
    ],
}


def editions_for(book: str) -> dict[str, dict]:
    sections = {"0": "Introduction" if book == "muslim" else "", "1": "Faith", "2": "Virtue"}
    editions = {}
    for lang in ("ar", "en", "ur"):
        rows = [{**base, "text": texts[lang] or ""} for texts, base in CORPUS[book]]
        for row, (_, base) in zip(rows, CORPUS[book], strict=True):
            if book == "muslim" and base["reference"]["book"] == 0:
                row.pop("arabicnumber")
        if book == "muslim" and lang == "ur":
            heading = {"hadithnumber": 0, "text": "heading", "grades": [], "reference": {"book": 0, "hadith": 0}}
            rows.insert(0, heading)
        editions[lang] = {"metadata": {"sections": sections}, "hadiths": rows}
    return json.loads(json.dumps(editions), parse_float=str)


def build_corpus(path: Path) -> None:
    import sqlite3

    db = sqlite3.connect(path)
    db.executescript(SCHEMA + WORD_LIST_SCHEMA)
    for book in CORPUS:
        for record in join_records(book, editions_for(book)):
            insert_record(db, record)
    build_word_list(db)
    mark_pointers(db)
    db.commit()
    db.close()


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture(scope="session")
def corpus_path(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("corpus") / "hadith.sqlite"
    build_corpus(path)
    return path


@pytest.fixture
def store(corpus_path):
    store = HadithStore(corpus_path)
    yield store
    store.close()
