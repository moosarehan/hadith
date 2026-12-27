import sqlite3

import pytest

from app.config import Settings
from app.corpus.chunking import MAX_WORDS, chunk_text
from app.corpus.citations import Reference, muslim_citation, parse_citation, parse_references
from app.corpus.grades import classify_grade, compute_authenticity, is_not_prophetic
from app.corpus.loader import build_database
from app.corpus.normalize import normalize
from app.db.hadith_store import HadithStore, IntegrityError
from tests.conftest import LONG_TEXT, ROOT, build_corpus


@pytest.mark.parametrize(
    ("number", "expected"),
    [("2564.01", ("2564", "a")), ("1.26", ("1", "z")), ("55", ("55", None)), (None, (None, None))],
)
def test_muslim_citation(number, expected):
    assert muslim_citation(number) == expected


def test_bad_muslim_number_is_loud():
    with pytest.raises(ValueError):
        muslim_citation("12.27")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bukhari 1", Reference("bukhari", "1")),
        ("Sahih Muslim 2564a", Reference("muslim", "2564", "a")),
        ("muslim 2564 B", Reference("muslim", "2564", "b")),
        ("بخاری 1", Reference("bukhari", "1")),
        ("بخاری شریف حدیث نمبر ۵", Reference("bukhari", "5")),
        ("صحيح مسلم ٢٥٦٤", Reference("muslim", "2564")),
        ("bukhari hadees number 5", Reference("bukhari", "5")),
        ("Bukhari 402.2", Reference("bukhari", "402.2")),
        ("सहीह बुखारी १", Reference("bukhari", "1")),
        ("Abu Dawood 12", Reference("abudawud", "12")),
        ("Sunan an-Nasai 7", Reference("nasai", "7")),
        ("Jami at-Tirmidhi 9", Reference("tirmidhi", "9")),
        ("Ibn Majah 3930.2", Reference("ibnmajah", "3930.2")),
    ],
)
def test_parse_references(text, expected):
    assert parse_references(text).references == [expected]


@pytest.mark.parametrize("text", ["Sabr par hadith", "solve 12 x 8", "how should a muslim pray"])
def test_no_reference(text):
    assert parse_references(text).references == []


def test_parse_citation_rejects_junk():
    assert parse_citation("muslim", "2564a") == Reference("muslim", "2564", "a")
    assert parse_citation("muslim", "1 OR 1=1") is None
    assert parse_citation("unknown", "1") is None


def test_lookup_variants_and_numbering_trap(store):
    assert store.find_ids(Reference("muslim", "2564")) == ["muslim:6541", "muslim:6542", "muslim:6543"]
    assert store.find_ids(Reference("muslim", "2564", "b")) == ["muslim:6542"]
    assert store.find_ids(Reference("bukhari", "402.2")) == ["bukhari:402.2"]
    assert store.find_ids(Reference("bukhari", "402")) == []


def test_missing_languages_headings_and_unmapped(store):
    assert store.get_many(["bukhari:6"]) == []  # empty in all three
    assert store.get_many(["muslim:0"]) == []  # Urdu heading
    third = store.get_many(["bukhari:3"])[0]
    assert third.text_ur is None and third.text_en
    intro, unmapped = store.get_many(["muslim:1", "muslim:128"])
    assert intro.is_introduction and intro.authenticity == "ungraded"
    assert intro.chapter_name == "Introduction"
    assert not unmapped.is_introduction and unmapped.chapter_name is None
    assert unmapped.citation_label == "Sahih Muslim, citation number unavailable (dataset no. 128)"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Very Daif", "very_daif"), ("Daif Isnaad", "daif"), ("Hasan Sahih", "sahih"),
        ("Shadh", "daif"), ("Munkar", "daif"), ("Batil", "mawdu"), ("Mawdu", "mawdu"),
        ("-", "unclassified"), ("Maqtu", "unclassified"), ("Mauquf", "unclassified"),
        ("Isnaad Malool", "unclassified"), ("Isnaad Hasan", "hasan"),
        ("Sahih Bukhari (1023) Sahih Muslim (894)", "sahih"), ("Sahih Maqtu", "sahih"),
    ],
)
def test_grade_classes(raw, expected):
    assert classify_grade(raw) == expected


def test_not_prophetic_flag():
    assert all(map(is_not_prophetic, ["Sahih Maqtu", "Daif Muquf", "Mauquf"]))
    assert not is_not_prophetic("Sahih")


@pytest.mark.parametrize(
    ("classes", "expected"),
    [
        (["sahih", "daif"], "disputed"), (["hasan", "very_daif"], "disputed"),
        (["sahih", "mawdu"], "mawdu"), (["sahih", "hasan"], "hasan"), (["sahih"], "sahih"),
        (["daif", "very_daif"], "daif"), (["unclassified"], "ungraded"), ([], "ungraded"),
        (["sahih", "unclassified"], "sahih"),
    ],
)
def test_authenticity(classes, expected):
    assert compute_authenticity("abudawud", False, classes) == expected


def test_collection_authenticity():
    assert compute_authenticity("bukhari", False, []) == "sahih_by_collection"
    assert compute_authenticity("muslim", True, []) == "ungraded"


def test_normalize():
    assert normalize("إِنَّمَا الأَعْمَالُ ﷺ", "ar") == "انما الاعمال"
    assert normalize("كتاب\u200cي", "ur") == "کتابی"
    assert normalize("The Prophet (ﷺ) SAID", "en") == "the prophet said"


def test_chunking_overlaps_and_loses_nothing():
    assert chunk_text("short text") == ["short text"]
    words = LONG_TEXT.split()
    chunks = [chunk.split() for chunk in chunk_text(LONG_TEXT)]
    assert len(chunks) > 1 and all(len(chunk) <= MAX_WORDS for chunk in chunks)
    rebuilt = chunks[0] + [word for chunk in chunks[1:] for word in chunk[50:]]
    assert rebuilt == words


def test_tampered_text_is_refused(tmp_path):
    path = tmp_path / "h.sqlite"
    build_corpus(path)
    db = sqlite3.connect(path)
    db.execute("UPDATE hadiths SET text_en = 'changed' WHERE hadith_id = 'bukhari:1'")
    db.commit()
    db.close()
    with pytest.raises(IntegrityError):
        HadithStore(path).get_many(["bukhari:1"])


def test_wrong_count_fails_and_keeps_old_database(tmp_path, monkeypatch):
    raw = ROOT / "data" / "raw"
    if not (raw / "eng-muslim.json").exists():
        pytest.skip("raw data not downloaded")
    monkeypatch.setitem(__import__("app.corpus.loader", fromlist=["x"]).EXPECTED_COUNTS, "muslim", 1)
    target = tmp_path / "h.sqlite"
    target.write_text("old", encoding="utf-8")
    with pytest.raises(RuntimeError, match="expected 1 usable records"):
        build_database(raw, target, ["muslim"])
    assert target.read_text(encoding="utf-8") == "old"


def test_settings_reject_wildcards():
    with pytest.raises(ValueError):
        Settings(_env_file=None, cors_origins="*")
    with pytest.raises(RuntimeError):
        Settings(_env_file=None, jwt_secret="short").require_server_secrets()


def test_real_corpus_matches_source_bytes():
    """Every stored text equals the downloaded text exactly."""
    from app.corpus.loader import read_edition

    path = ROOT / "data" / "hadith.sqlite"
    if not path.exists():
        pytest.skip("corpus not built")
    db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    for lang in ("ar", "en", "ur"):
        source = {str(h["hadithnumber"]): h["text"] for h in read_edition(ROOT / "data/raw", lang, "muslim")["hadiths"]}
        rows = db.execute(f"SELECT hadith_number, text_{lang} FROM hadiths WHERE collection = 'muslim'")
        assert all((text or "") == source[number] for number, text in rows)
