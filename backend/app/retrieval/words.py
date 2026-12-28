"""The words that the stored hadiths really contain.

A search only finds words as they are written there. These helpers correct a misspelled Urdu word,
add the other written forms of a word, and suggest what a Roman Urdu word may stand for.
"""

import re
import sqlite3
from collections.abc import Iterable
from itertools import product

from app.corpus.normalize import normalize
from app.roman import spells

LANGS = ("ur", "ar")
MAX_FORMS = 6
MAX_SUGGESTIONS = 5
COMMON = 1500  # a word in more passages, such as "said" or "people", tells nothing
RARE = 3  # a word in fewer passages is often a slip in the source
# Arabic writes the article and short prepositions as part of the word.
_AR_PREFIXES = ("", "ال", "و", "وال", "ب", "بال", "ل", "لل", "ف", "فال")
_LITTLE_WORDS = frozenset(
    "kya kia hai hain hota hoti hote hona hone karna karne karen karein kare karo karta karti kaise kaisa"
    " kaisi kaun kaunsi kaunsa kab kyun kahan kitna kitni kitne kuch koi mein main mai mujhe mere meri mera"
    " aap apna apne apni tum hum wala wale wali liye baare baray bare aur bhi nahi nahin ye yeh woh wo jis jab"
    " agar phir par per dena dene lena lene batao bataen batayen bataiye dikhao sakta sakti sakte chahiye"
    " hadith hadees hadis ahadith ahadees the and for with about what".split()
)
# They only join a sentence. A checker took the "والی" of "a woman who imitates men" for a guardian.
JOINING_WORDS = frozenset(
    "والا والی والے والوں والیاں جیسے جیسا جیسی بلکہ حالانکہ کیونکہ چونکہ یعنی مطلب تاکہ لیے لئے ہوگا ہوگی ہوتا ہوتی ہوتے ہوئے ہوئی"
    " رہا رہی رہے گیا گئی گئے سکتا سکتی سکتے جاتا جاتی جاتے".split()
)
_LOOSE = {
    "ب": "b", "پ": "p", "ت": "t", "ٹ": "t", "ط": "t", "ث": "st", "ج": "j", "چ": "C", "خ": "K", "د": "d",
    "ڈ": "d", "ذ": "zd", "ر": "r", "ڑ": "rd", "ز": "z", "ژ": "z", "س": "s", "ش": "S", "ص": "s", "ض": "zd",
    "ظ": "z", "غ": "G", "ف": "f", "ق": "k", "ک": "k", "گ": "g", "ل": "l", "م": "m", "ن": "n",
}  # fmt: skip
_ROMAN_UNITS = re.compile(r"kh|gh|ch|sh|th|dh|bh|ph|jh|rh|zh|[b-df-hj-np-tv-z]")
_ROMAN = {
    "kh": "K", "gh": "G", "ch": "C", "sh": "S", "th": "t", "dh": "d", "bh": "b", "ph": "f", "jh": "j",
    "rh": "r", "zh": "z", "q": "k", "c": "k", "h": "", "w": "", "v": "", "y": "", "x": "ks",
}  # fmt: skip
_LONG_VOWELS = (
    (re.compile(r"aa"), "اع"),
    (re.compile(r"[ao]u|oo|(?<!o)o(?![ohu])|u$|[wv]"), "و"),
    (re.compile(r"[ae]i|ay|ee|ie|(?<![ei])e(?![eihy])|(?<![ae])i$|(?<!a)y"), "یےئ"),
)


def _squeeze(key: str) -> str:
    return re.sub(r"(.)\1+", r"\1", key)


def _urdu_keys(word: str) -> set[str]:
    """Consonants only, with letters that sound alike written alike."""
    word = word.replace("کھ", "خ").replace("گھ", "غ").replace("پھ", "ف")
    keys = set()
    for spelling in {word, re.sub(r"(?<=[اوی])ن(?=\w)", "", word)}:  # مونچھ is often "mooch"
        sounds = [_LOOSE[letter] for letter in spelling if letter in _LOOSE]
        if sum(len(sound) > 1 for sound in sounds) <= 4:
            keys |= {_squeeze("".join(choice)) for choice in product(*sounds)}
    return keys


def _roman_keys(word: str) -> list[str]:
    units = _ROMAN_UNITS.findall(word.lower())
    key = _squeeze("".join(_ROMAN.get(unit, unit) for unit in units))
    # A final n may only mark a nasal vowel: "janwaron" is جانوروں.
    return [key, key[:-1]] if key.endswith("n") else [key]


def _missing_vowels(roman: str, urdu: str) -> int:
    """Long vowels are written in Urdu, so "sona" is سونا rather than سنا, and "jamai" is جمائی."""
    missing = 0
    for sound, letters in _LONG_VOWELS:
        missing += max(0, len(sound.findall(roman)) - sum(letter in letters for letter in urdu))
    return missing


def _words_of(text: str) -> list[str]:
    return re.findall(r"\w+", normalize(text, "ur"))


def _shape(word: str) -> str:
    """The word as it sounds, with its written vowels: گھیبت, گیبت and غیبت are the same."""
    for pair, letter in (("کھ", "خ"), ("گھ", "غ"), ("پھ", "ف"), ("گ", "غ"), ("ے", "ی"), ("ح", "ہ")):
        word = word.replace(pair, letter)
    return _squeeze("".join(_LOOSE[c][0] if c in _LOOSE else c for c in word if c not in "ھعء"))


def _urdu_forms(word: str) -> list[str]:
    """Singular, plural and oblique: روزہ, روزے, روزوں."""
    stems = [word]
    for ending in ("یوں", "یاں", "وں", "یں", "ے", "ہ", "ا"):
        if word.endswith(ending) and len(word) - len(ending) >= 2:
            stems.append(word[: -len(ending)] + ("ی" if ending in ("یوں", "یاں") else ""))
            break
    forms = [word]
    for stem in stems:
        endings = ("", "اں", "وں") if stem.endswith("ی") else ("", "ہ", "ا", "ے", "وں", "یں")
        forms += [stem + ending for ending in endings]
    return forms


def _arabic_forms(word: str) -> list[str]:
    bare = word
    for prefix in ("وال", "بال", "فال", "لل", "ال"):
        if word.startswith(prefix) and len(word) - len(prefix) >= 2:
            bare = word[len(prefix) :]
            break
    return [word, *(prefix + bare for prefix in _AR_PREFIXES)]


class Vocabulary:
    """How many passages contain each Urdu and Arabic word, and what the Urdu ones mean."""

    def __init__(self, counts: dict[str, dict[str, int]], meanings: dict[str, str]) -> None:
        self._counts = counts
        self._meanings = meanings
        self._by_sound: dict[str, list[str]] = {}
        self._by_shape: dict[str, str] = {}
        for word in sorted(counts["ur"], key=lambda word: -counts["ur"][word]):
            self._by_shape.setdefault(_shape(word), word)
            for key in _urdu_keys(word):
                self._by_sound.setdefault(key, []).append(word)

    @classmethod
    def load(cls, db: sqlite3.Connection) -> "Vocabulary":
        counts = {}
        for lang in LANGS:
            table = f"temp.words_{lang}"
            db.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS {table} USING fts5vocab(main, 'fts_{lang}', 'row')")
            counts[lang] = {row[0]: row[1] for row in db.execute(f"SELECT term, doc FROM {table}")}
        meanings = {row[0]: row[1] for row in db.execute("SELECT word, meaning FROM urdu_words")}
        return cls(counts, meanings)

    def count(self, word: str, lang: str) -> int:
        return self._counts[lang].get(normalize(word, lang), 0)

    def forms(self, word: str, lang: str) -> list[str]:
        """The written forms of a normalized word that occur in the hadiths, the word itself first."""
        known = self._counts[lang]
        forms = _urdu_forms(word) if lang == "ur" else _arabic_forms(word)
        found = [form for form in dict.fromkeys(forms) if form in known]
        return sorted(found, key=lambda form: (form != word, -known[form]))[:MAX_FORMS]

    def new_words(self, text: str, passages: Iterable[str | None]) -> list[str]:
        """The words of an Urdu text that stand in none of the Urdu passages, in whatever form.

        A wrong word in a retold hadith is nearly always one of them. Words that are common in all
        hadiths are left out, and those that only join a sentence.
        """
        there = {word for passage in passages for word in _words_of(passage or "")}
        there |= {form for word in there for form in _urdu_forms(word)}
        return [
            word for word in dict.fromkeys(_words_of(text))
            if len(word) > 2 and word not in JOINING_WORDS and self._counts["ur"].get(word, 0) <= COMMON and there.isdisjoint(_urdu_forms(word))
        ]  # fmt: skip

    def corrected(self, text: str) -> str:
        """Urdu text in which a word that no hadith contains gives way to one that sounds the same."""

        def right(match: re.Match[str]) -> str:
            word = normalize(match[0], "ur")
            if len(word) < 3 or self.forms(word, "ur"):
                return match[0]
            return self._by_shape.get(_shape(word), match[0])

        return re.sub(r"\w+", right, text)

    def possible_words(self, question: str) -> dict[str, list[str]]:
        """What each word of a Roman Urdu question may be, as "جمائی (yawning)".

        Everyday little words are left out.
        """
        words = dict.fromkeys(re.findall(r"[a-z'’]+", question.lower()))
        found = {}
        for word in words:
            if len(word) > 2 and word not in _LITTLE_WORDS and (known := self.suggestions(word)):
                found[word] = [
                    f"{urdu} ({meaning})" if (meaning := self._meanings.get(urdu)) else urdu
                    for urdu in known
                ]
        return found

    def suggestions(self, roman: str) -> list[str]:
        """Urdu words that a word in Latin letters may stand for, the likeliest first."""
        roman = roman.lower()
        found = [
            word
            for key in _roman_keys(roman)
            for word in self._by_sound.get(key, ())
            if self._counts["ur"][word] >= RARE and spells(roman, word, loose=True)
        ]
        def rank(word: str) -> tuple[int, int]:
            return _missing_vowels(roman, word), -self._counts["ur"][word]

        return sorted(dict.fromkeys(found), key=rank)[:MAX_SUGGESTIONS]

