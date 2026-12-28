"""Roman Urdu, spellings and scripts: everything that code knows about words."""

import re
import sqlite3

import pytest

from app.corpus.loader import WORD_LIST_SCHEMA
from app.corpus.word_list import build_word_list
from app.graph.intent import names_chapter
from app.language import foreign_words, in_script, with_own_letters, written_language
from app.retrieval.keyword import match_expression
from app.retrieval.words import Vocabulary
from app.roman import spells
from app.romanize import listed_words, romanize, spell
from tests.conftest import ROOT


@pytest.mark.parametrize("roman, urdu", [
    ("gheebat", "غیبت"), ("ghibat", "غیبت"), ("bughz", "بغض"), ("tehqeer", "تحقیر"), ("tahqir", "تحقیر"),
    ("surtein", "صورتیں"), ("maal", "مال"), ("aamaal", "اعمال"), ("namaz", "نماز"), ("namaaz", "نماز"),
    ("waalid", "والد"), ("walid", "والد"), ("roza", "روزہ"), ("rozay", "روزے"), ("hai", "ہے"), ("mein", "میں"),
    ("aakhirat", "آخرت"), ("Quran", "قرآن"), ("khwahish", "خواہش"), ("khahish", "خواہش"), ("zakat", "زکاۃ"),
])  # fmt: skip
def test_usual_spellings_are_the_word(roman, urdu):
    assert spells(roman, urdu)


@pytest.mark.parametrize("roman, urdu", [
    ("tehreer", "تحقیر"), ("bagh", "بغض"), ("tasveeron", "صورتوں"), ("amalon", "مال"), ("walid", "ولی"),
    ("hasad", "حساب"), ("jumma", "جمائی"),
])  # fmt: skip
def test_a_word_that_only_looks_alike_is_found(roman, urdu):
    assert not spells(roman, urdu)


@pytest.mark.parametrize("urdu, roman", [
    ("نبی کریم صلی اللہ علیہ وسلم نے فرمایا کہ غیبت، حسد اور بغض نہ رکھو۔", "Nabi Kareem ﷺ ne farmaya ke gheebat, hasad aur bughz na rakho."),
    ("کسی کی تحقیر نہ کرو؛ اللہ صورتوں اور اموال کو نہیں دیکھتا۔", "Kisi ki tehqeer na karo; Allah sooraton aur amwaal ko nahi dekhta."),
    # Words with two readings
    ("عمر رضی اللہ عنہ کی عمر لمبی ہوئی۔", "Umar razi Allahu anhu ki umr lambi hui."),
    ("وہ دوسروں کو کشتی میں گرا دے، اور نوح کی کشتی۔", "Woh doosron ko kushti mein gira de, aur Nooh ki kashti."),
    ("سبیعہ بنت حارث اور خولہ کو ان کا کفو ملا۔", "Subaia bint Haris aur Khawla ko un ka kufu mila."),
    ("صحابة نے کہا: پہلوان وہ ہے۔", "Sahaba ne kaha: pehelwan woh hai."),
    ("اس طرح اس نے کہا کہ میں روزے سے ہوں۔", "Is tarah us ne kaha ke main roze se hoon."),
    ("جو لوگ مسجد میں ہوں، وہ بھائی بن جائیں۔", "Jo log masjid mein hon, woh bhai ban jayein."),
    ("کیا اللہ کی قسم تین قسم کے لوگ آئے؟", "Kya Allah ki qasam teen qism ke log aaye?"),
    ("والدین سے حسن سلوک کرو۔ اہل بیت سے محبت کرو۔", "Walidain se husn-e-sulook karo. Ahl-e-bait se mohabbat karo."),
    ("تم جانتے ہو کہ غیبت کیا ہے؟ وہ کیا کہتے ہیں؟", "Tum jante ho ke gheebat kya hai? Woh kya kehte hain?"),
    ("اللہ نے اسے حرام کیا ہے۔ ثابت ہوا۔", "Allah ne usay haram kiya hai. Sabit hua."),
    ("حسان بن ثابت اور عبداللہ بن ابی بن سلول", "Hassan bin Sabit aur Abdullah bin Ubayy bin Salul"),
    ("ابی بن کعب اور علی بن ابی طالب کی براءت", "Ubayy bin Kaab aur Ali bin Abi Talib ki bara'at"),
    ("بےگناہ بچہ، بےشک", "Begunah bachcha, beshak"),
    # Endings, names and words that no list knows
    ("تصویروں کی چنگاریاں ابوذر اور ابوقلابہ نے ۱۰ بار دیکھیں۔", "Tasveeron ki chingariyan Abu Zar aur Abu Qalaba ne 10 baar dekhein."),
    ("fatwa نہیں", "Fatwa nahi"),
    ("خائن اور نائب کو فائدہ نہیں۔", "Khain aur naib ko faida nahi."),
    ("راندے ہوئے شیطان نے غصہ نگلا، وہ نگلتا ہے", "Raande hue shaitan ne ghussa nigla, woh nigalta hai"),
])  # fmt: skip
def test_urdu_is_spelled_in_latin_letters(urdu, roman):
    assert romanize(urdu) == roman


def test_the_list_spells_every_word_so_that_it_is_read_as_that_word():
    """Against slips in the list. A few usual spellings leave a letter out or keep the Arabic one."""
    words = {urdu: latin for urdu, latin in listed_words().items() if " " not in urdu}
    odd = [w for w, latin in words.items() if not spells(re.sub("[ -]", "", latin), w)]
    assert len(words) > 4000 and len(odd) < 90, odd


def test_the_list_knows_nearly_every_word_of_the_hadiths():
    path = ROOT / "data" / "hadith.sqlite"
    if not path.exists():
        pytest.skip("corpus not built")
    with sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True) as db:
        words = [r for r in db.execute("SELECT word, hadiths FROM urdu_words") if not r[0].isascii()]
    assert len(words) > 10_000 and all(re.fullmatch(r"[A-Za-z -]+", spell(word)) for word, _ in words[:3000])
    known = sum(count for word, count in words if word in listed_words())
    assert known > 0.9 * sum(count for _, count in words)


COUNTS = {
    "ur": {"غیبت": 40, "غائب": 30, "جمائی": 9, "جمعے": 60, "نماز": 900, "نمازیں": 90, "روزہ": 300, "روزوں": 50, "جمایا": 1},
    "ar": {"الغيبه": 12, "غيبه": 3, "صبر": 60, "الصبر": 80, "والصبر": 9},
}


@pytest.fixture
def words():
    return Vocabulary(COUNTS, {"جمائی": "yawns, yawning"})


def test_a_misspelled_urdu_word_is_corrected(words):
    assert words.corrected("گھیبت کا گناہ") == "غیبت کا گناہ"
    assert words.corrected("نماز میں غیبت") == "نماز میں غیبت"
    assert words.corrected("ٹیلیفون") == "ٹیلیفون"  # no hadith has it, and nothing sounds like it


class Store:
    """English passages, and the word counts from above for the other languages."""

    def __init__(self, words, *passages):
        self.vocabulary = words
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE fts_en USING fts5(search_text, tokenize='porter unicode61')")
        self.db.executemany("INSERT INTO fts_en VALUES (?)", [(text,) for text in passages])

    def connection(self):
        return self.db

    def find(self, query):
        found = self.db.execute("SELECT search_text FROM fts_en WHERE fts_en MATCH ?", [match_expression(query, "en", self)])
        return {row[0] for row in found}


def test_written_forms_are_searched_when_the_word_itself_is_rare(words):
    store = Store(words)
    assert match_expression("صبر", "ar", store) == '"صبر"'
    assert words.forms("غيبه", "ar") == ["غيبه", "الغيبه"]
    assert words.forms("روزے", "ur") == ["روزہ", "روزوں"]
    assert match_expression("روزے", "ur", store) == '"روزے" OR "روزہ" OR "روزوں"'
    assert match_expression('x" OR (', "ur", store) == '"x" OR "OR"'  # quoted, so not an operator


def test_a_rare_english_word_is_found_in_one_piece_and_in_two(words):
    written = {"do you know what backbiting is", "he forbade back-biting", "the sin of back biting"}
    store = Store(words, *written, "a dog was biting his back", *["fasting in ramadan"] * 40, "ram adan")
    assert store.find("punishment of backbiting") == written
    assert store.find("back-biting") == written | {"a dog was biting his back"}
    assert store.find("fasting-ramadan") == {"fasting in ramadan"}
    assert match_expression("x" * 5000, "en", store).count("OR") == 0


def test_what_a_roman_word_may_stand_for(words):
    found = words.possible_words("Namaz mein jamai aye to kya karein?")
    assert "جمائی (yawns, yawning)" in found["jamai"] and found["namaz"] == ["نماز"]
    assert not {"mein", "kya", "karein"} & set(found)  # little words help nobody
    assert "جمایا" not in found["jamai"]  # too rare to be more than a slip


def test_scripts():
    assert foreign_words("یہ 類 لفظ ہے ﷺ", "ur") == ["類"] and foreign_words("यह ٹھیک है", "hi") == ["ٹھیک"]
    assert foreign_words("yeh дом hai", "roman_ur") == ["дом"] and foreign_words("هذا ٹھیک", "ar") == ["ٹھیک"]
    assert foreign_words("Qurʾān, 3 times", "en") == [] and foreign_words("YouTube دیکھنا", "ur", "youtube?") == []
    assert in_script("पेट بھر کھانا eating", "ur") == "بھر کھانا"
    assert with_own_letters("كتاب ي", "ur") == "کتاب ی" and with_own_letters("کتاب", "ar") == "كتاب"
    assert written_language("roman_ur") == "ur" and written_language("hi") == "hi"


@pytest.mark.parametrize("text, named", [
    ("hadith on fasting", False), ("from the chapter on fasting", True), ("Kitab us Saum se hadith", True),
    ("روزے کے باب سے حدیث", True), ("محبوب عمل کون سا ہے؟", False),
])  # fmt: skip
def test_only_a_named_chapter_is_a_filter(text, named):
    assert names_chapter(text) is named


def word_list(rows):
    db = sqlite3.connect(":memory:")
    db.executescript("CREATE TABLE hadiths (hadith_id, text_en, text_ur);" + WORD_LIST_SCHEMA)
    db.executemany("INSERT INTO hadiths VALUES (?,?,?)", rows)
    build_word_list(db)
    return db


def test_meanings_come_from_the_parallel_texts():
    other = [(f"o{n}", f"The devil ran away from the call to prayer {n}", "لوگوں نے نماز پڑھی") for n in range(40)]
    yawn = [(f"y{n}", f"Yawning is from the devil {n}", "جمائی شیطان سے ہے") for n in range(4)]
    names = [(f"n{n}", f"Hafsa spoke {n}", "حفصہ بولیں") for n in range(4)]
    db = word_list(other + yawn + names)
    meanings = dict(db.execute("SELECT word, meaning FROM urdu_words"))
    assert "yawning" in meanings["جمائی"] and meanings["حفصہ"] == ""  # a name says nothing


def test_only_a_text_that_stops_inside_a_word_is_cut():
    many = [(f"m{n}", "He prayed with the messenger and", None) for n in range(400)]
    db = word_list([*many, ("cut", "He sat with the messeng", None), ("odd", "He was called Zayd bin Zubayd", None)])
    assert [row[0] for row in db.execute("SELECT hadith_id FROM cut_translations")] == ["cut"]


def test_words_that_no_hadith_contains_are_found():
    words = Vocabulary({"ur": {"فرمایا": 30000, "بلی": 20, "کتا": 90}, "ar": {}}, {})
    hadith = "آپ نے فرمایا: ایک عورت کو بلیوں کی وجہ سے عذاب ہوا۔"
    assert words.new_words("عورت کو ایک بلی کی وجہ سے عذاب ہوا۔", [hadith, None]) == []
    assert words.new_words("نبی ﷺ نے فرمایا کہ عورت کو کتے کی وجہ سے عذاب ہوا۔", [hadith]) == ["نبی", "کتے"]
    assert words.new_words("ایک عورت کو باندھنے والی کہا، یعنی عذاب ہوا۔", [hadith]) == ["باندھنے", "کہا"]  # not والی, which only joins
