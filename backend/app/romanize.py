"""Urdu sentences in Latin letters, for people who type Roman Urdu.

A model slips when it writes Latin letters: it wrote "tehreer" (writing) for تحقیر (contempt). So an
answer is written and checked in Urdu script, and code spells it from the list in roman_words.txt.
"""

import re
import unicodedata
from collections.abc import Callable
from functools import lru_cache, partial
from pathlib import Path

WORDS = Path(__file__).with_name("roman_words.txt")

_SAME = str.maketrans(
    {"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ۀ": "ہ", "ۂ": "ہ", "ة": "ۃ", "أ": "ا", "إ": "ا", "ٱ": "ا"}
    | {"ۓ": "ئے", "،": ",", "؛": ";", "؟": "?", "۔": "."}
    | {chr(ord("۰") + n): str(n) for n in range(10)}
    | {chr(ord("٠") + n): str(n) for n in range(10)}
)
# (ending, last letter of the listed word, what its Latin form loses, what it gets instead)
_ENDINGS = (
    ("یوں", "ی", "", "yon"), ("وں", "ا", "a", "on"), ("وں", "ہ", "a", "on"), ("وں", "", "", "on"),
    ("ویں", "", "", "wein"), ("واں", "", "", "waan"), ("ؤں", "", "", "un"),
    ("ئیے", "", "", "iye"), ("یے", "", "", "iye"),
    ("ئیں", "", "", "yein"), ("یں", "", "", "ein"), ("یاں", "ی", "", "yan"), ("یات", "ی", "", "yat"),
    ("تیں", "", "", "tein"), ("تا", "", "", "ta"), ("تے", "", "", "te"), ("تی", "", "", "ti"),
    ("نا", "", "", "na"), ("نے", "", "", "ne"), ("نی", "", "", "ni"),
    ("گی", "ہ", "a", "gi"), ("گی", "", "", "gi"),
    ("ئے", "", "", "ye"), ("ئی", "", "", "yi"), ("یا", "", "", "ya"), ("ؤ", "", "", "o"), ("وا", "", "", "wa"),
    ("ے", "ا", "a", "e"), ("ے", "ہ", "a", "e"), ("ی", "ا", "a", "i"), ("ی", "ہ", "a", "i"),
    ("ا", "", "", "a"), ("ے", "", "", "e"), ("ی", "", "", "i"), ("و", "", "", "o"),
    ("یت", "", "", "iyat"), ("ات", "", "", "aat"), ("دار", "", "", "dar"), ("مند", "", "", "mand"),
    ("گار", "", "", "gar"), ("پن", "", "", "pan"),
)  # fmt: skip
# Words with a second reading: (word, reading, what stands before it, what follows it), both within
# the clause. An empty "before" is the beginning of a clause.
_READINGS = tuple(
    (word, reading, re.compile(f"(?:{before})$"), re.compile(after))
    for word, reading, before, after in (
        ("میں", "main", r"^|\b(?:کہ|تو|اور|اگر|جب|پھر|لیکن|کیا|یا|جبکہ|بیشک)", ""),
        ("میں", "main", "", r"نے\b"),
        ("تو", "tu", "", r"(?:نے|میرا|ہمارا)\b"),
        ("کیا", "kya", r"^|\b(?:کہ|اور|تو|پھر)", r"(?!گیا|جا|کرو)"),
        ("کیا", "kya", "", r"(?:چیز|کچھ|کیا|حال|مطلب|معنی|فرق)\b"),
        ("کیا", "kya", "", r"(?:کہت|کہو|کہیں|کہوں|جانت|چاہت|سمجھت|فرمات|دیکھت|ہوتا|ہوتی|ہوگا|ہو گا)"),
        # "He has done it" needs نے before it, "what is it" has none.
        ("کیا", "kya", r"(?:^|\bکہ )(?:(?!\b(?:نے|کہ)\b).)*", r"(?:ہے|ہیں)(?:$| اور\b)"),
        ("ابی", "Ubayy", "", r"بن\b"),
        ("ابی", "Ubayy", r"\bعبداللہ بن", r"$|(?:نے|کو|کا|کی|کے|سے|پر|اور|بھی|منافق|جو|تھا)\b"),
        ("اس", "is", "", r"(?:طرح|لیے|لئے|وجہ|بات|حدیث|دنیا|سلسل|امت|دین|معامل|حالت|صورت|طریق|موقع|بارے|قدر|آیت|قرآن|کتاب)"),
        ("ان", "in", "", r"(?:احادیث|حدیثوں|دونوں|سب|تینوں|چاروں|باتوں|چیزوں|الفاظ|کلمات|آیات)\b"),
        ("بن", "ban", "", r"(?:جا(?:ئ|ت|ؤ|ن|\b)|گی|گئ|کر\b|سک|رہ|چک)"),
        ("عمر", "umr", "", r"(?:میں|بڑھ|بھر|دراز|لمبی|کم|زیادہ|گزر|گھٹ|طویل)"),
        ("عمر", "umr", r"\b(?:کی|لمبی|اپنی|تمہاری|میری|تیری|ہماری|طویل|پوری|ساری|کم|زیادہ)", r"(?!رضی|بن|فاروق|نے)"),
        ("قسم", "qism", r"\b(?:ایک|دو|تین|چار|پانچ|چھ|سات|ہر|کسی|کس|اس|کئی|پہلی|دوسری|تیسری|بہترین|بدترین)", ""),
        ("قدر", "qadr", r"\b(?:شب|کی|و)", ""),
        ("قدر", "qadr", "", r"(?:کر|و\b)"),
        ("محرم", "Muharram", r"\bماہ", ""),
        ("محرم", "Muharram", "", r"ک[ےای] (?:روز|مہین|دس|نو|پہل)"),
        ("دینی", "deni", "", r"(?:چاہ|پڑ|ہوگی|ہو گی|تھی)"),
        ("منی", "Mina", "", r"(?:میں\b|پہنچ|کے (?:دن|مقام|میدان)|کی طرف|گئے|آئے)"),
        ("سو", "so", "", r"(?:جا|گی|گئ|رہ|کر)"),
        ("سن", "san", "", r"\d"),
        ("کشتی", "kushti", "", r"(?:لڑ|جیت|ہار|میں (?:گرا|پچھاڑ|ہرا|جیت|غالب|مات)|کے مقابل)"),
        ("کشتی", "kushti", r"\b(?:پہلوان|پہلوانی|لوگوں کو|دوسروں کو|دوسرے کو)", ""),
        ("دور", "daur", r"\b(?:کے|اس|ہر|آخری|پہلے)", r"میں\b"),
        ("بلا", "bula", "", r"(?:کر|لی|لو|لا|رہ|بھیج|دو|دے)"),
        ("بلا", "bala", r"\b(?:ہر|کوئی|کسی|یہ|کی)", ""),
        ("بنا", "bina", r"\bکے", ""),
        ("ستر", "satr", "", r"(?:کو|کی|پوشی|چھپ|ڈھ|کھ|دیکھ|پر)"),
        ("مردوں", "murdon", "", r"کو (?:زندہ|گالی|برا|کفن|دفن)"),
        ("کھلا", "khila", "", r"(?:کر|دی|دو|دے|رہ)"),
        ("لوٹ", "loot", "", r"(?:مار|کھسوٹ|کا مال)"),
        ("مالک", "malik", r"(?<!\bبن)(?<!\bامام)(?<!\bابن)", r"(?!بن\b|رضی|رحمہ)"),
        ("خطاب", "Khattab", r"\b(?:بن|ابن)", ""),
        ("عالم", "aalam", r"\b(?:تمام|سارے|دونوں|پورے)", ""),
        ("اہل", "ahl-e-", "", r"(?!و\b|ہے|ہیں|ہو|نہیں|تھ)\w"),
    )
)  # fmt: skip
_PLAIN = {
    "ب": "b", "پ": "p", "ت": "t", "ٹ": "t", "ط": "t", "ث": "s", "ج": "j", "چ": "ch", "ح": "h", "خ": "kh",
    "د": "d", "ڈ": "d", "ذ": "z", "ر": "r", "ڑ": "r", "ز": "z", "ژ": "zh", "س": "s", "ش": "sh", "ص": "s",
    "ض": "z", "ظ": "z", "غ": "gh", "ف": "f", "ق": "q", "ک": "k", "گ": "g", "ل": "l", "م": "m", "ن": "n",
    "ں": "n", "ہ": "h", "ھ": "h", "ۃ": "t", "ا": "a", "ع": "a", "ی": "i", "ے": "e", "و": "o", "ئ": "", "ء": "",
}  # fmt: skip
_BLESSING = re.compile(r"صلی اللہ علیہ و ?(?:آلہ و ?)?سلم")
_TOKEN = re.compile(r"\w+|\W+")
_A_NAME_FOLLOWS = re.compile(r"\b(?:bin|bint|ibn) $", re.IGNORECASE)


def _letters(text: str) -> str:
    """One way of writing every Urdu letter, without vowel signs."""
    text = unicodedata.normalize("NFKC", text).translate(_SAME)
    text = re.sub("[یو]\u0670", "ا", text)  # تقویٰ is "taqwa" and زکوٰۃ is "zakat"
    text = "".join(c for c in text if not unicodedata.combining(c) and c not in "\u200c\u200d\u0640")
    return _BLESSING.sub("ﷺ", text)


@lru_cache(maxsize=1)
def listed_words() -> dict[str, str]:
    lines = WORDS.read_text(encoding="utf-8").splitlines()
    return {_letters(urdu): latin for urdu, latin in (line.split(" = ") for line in lines if line)}


@lru_cache(maxsize=1)
def _longest() -> int:
    return max(phrase.count(" ") + 1 for phrase in listed_words())


def _inflected(word: str, stems: Callable[[str], str]) -> str:
    """The word with another ending, or nothing: تصویروں comes from تصویر."""
    for ending, last, loses, gets in _ENDINGS:
        if not word.endswith(ending) or len(word) - len(ending) < 2:
            continue
        latin = stems(word[: -len(ending)] + last)
        if latin and " " not in latin and latin.endswith(loses):
            return latin.removesuffix(loses) + gets
    return ""


def _listed(word: str) -> str:
    """From the list, if need be with one or two other endings (بچاتیں: بچاتا, بچا)."""
    listed = listed_words()
    once = partial(_inflected, stems=lambda stem: listed.get(stem, ""))
    if word.endswith("ۃ") and word not in listed:  # صحابۃ is the Arabic spelling of صحابہ
        word = f"{word[:-1]}ہ"
    return listed.get(word) or once(word) or _inflected(word, stems=once)


def is_listed(word: str) -> bool:
    return bool(_listed(_letters(word)))


@lru_cache(maxsize=4096)
def spell(word: str) -> str:
    """One Urdu word in Latin letters. Only a word that no list knows is spelled letter by letter."""
    if word.isascii() or word == "ﷺ":
        return word
    if latin := _listed(word):
        return latin
    for prefix, latin in (("ابو", "Abu "), ("عبدال", "Abdul ")):  # names are often written as one word
        if word.startswith(prefix) and len(word) > len(prefix) + 2:
            rest = spell(word.removeprefix(prefix))
            return latin + rest[:1].upper() + rest[1:]
    if word.startswith("بے") and (rest := _listed(word.removeprefix("بے"))):  # بےگناہ, without a space
        return f"be{rest}"
    return letter_by_letter(word)


def letter_by_letter(word: str) -> str:
    """Every syllable without a written vowel gets an "a"."""
    word = word.replace("آ", "اا").replace("ؤ", "و")
    text = ""
    has_vowel = False
    for position, letter in enumerate(word):
        before, after = word[:position][-1:], word[position + 1 :]
        if letter == "ہ" and before and not after:
            sound = "a"
        elif letter in "یو" and after and (not before or before in "اع"):
            sound = "y" if letter == "ی" else "w"
        elif letter == "ی" and after:
            sound = "ee"
        elif letter == "ئ" and before == "ا" and after and after[0] not in "اویےؤ":
            sound = "i"  # خائن is "khain": without it a betrayer is called Khan
        else:
            sound = _PLAIN.get(letter, letter if letter.isascii() else "")
        text += sound
        if not sound or letter == "ھ":
            continue
        if sound[0] in "aeiou":
            has_vowel = True
        elif has_vowel:
            has_vowel = after[:1] in tuple("ھاعیےوئ")  # else this consonant ends the syllable
        elif after and not after.startswith(tuple("ھاعیےوئ")) and after != "ہ":
            text += "a"
            has_vowel = True
    return text


def _in_context(word: str, before: str, after: str, said: str) -> str:
    """`before` and `after` are the rest of the clause, `said` is its beginning in Latin letters."""
    if word == "ہوں":  # "I am" or "they may be"
        return "hoon" if re.search(r"\b(?:main|[tj]?a|rah[ai]|gay[ai])$|\bmain\b", said, re.IGNORECASE) else "hon"
    for ambiguous, reading, left, right in _READINGS:
        if word == ambiguous and left.search(before) and right.match(after):
            return reading
    return spell(word)


def romanize(text: str) -> str:
    """The same sentences in Latin letters, word by word."""
    result = ""
    for sentence in re.split(r"(?<=[.?!])(?=\s)", _letters(text)):
        written = "".join(map(_clause, re.split(r"([^\w\s]+)", sentence)))
        first = re.search(r"[^\W\d_]", written)
        result += written[: first.start()] + first[0].upper() + written[first.end() :] if first else written
    return result.strip()


def _clause(text: str) -> str:
    tokens = _TOKEN.findall(text)
    said = ""
    position = 0
    while position < len(tokens):
        if not tokens[position].strip():
            said += "" if said.endswith("-") else " "
            position += 1
            continue
        for words in range(_longest(), 1, -1):  # words and spaces take turns
            phrase = " ".join(tokens[position : position + 2 * words - 1 : 2])
            if phrase.count(" ") == words - 1 and phrase in listed_words():
                said += listed_words()[phrase]
                position += 2 * words - 1
                break
        else:
            before = " ".join("".join(tokens[:position]).split())
            after = " ".join("".join(tokens[position + 1 :]).split())
            latin = _in_context(tokens[position], before, after, said)
            # A listed word can also be a name: ثابت is "sabit" (proven), but "Hassan bin Sabit".
            said += latin[:1].upper() + latin[1:] if _A_NAME_FOLLOWS.search(said) else latin
            position += 1
    return said
