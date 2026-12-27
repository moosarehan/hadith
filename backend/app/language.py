"""Languages and scripts of questions and answers. Deterministic, no LLM."""

import re
import unicodedata

from app.ordinals import ordinal, word_set, words_of

LANGUAGE_NAMES = {
    "en": "English",
    "ur": "Urdu in Urdu script",
    "roman_ur": "Roman Urdu (Urdu written in Latin letters)",
    "hi": "Hindi in Devanagari script",
    "ar": "Arabic",
}
_ARABIC_SCRIPT = re.compile("[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]")
_DEVANAGARI = re.compile("[\u0900-\u097f]")
_LATIN = re.compile("[A-Za-z]")
_URDU_LETTERS = re.compile("[ٹڈڑںےہھۓیکگچپژ]")
_ROMAN_URDU = frozenset(
    "hai hain kya ka ki ke ko mein mai main par se aur batao bataen bataye bataiye dikhao dikhaen"
    " kaise kaun kaunsi nahi nahin karo karna karne kare karen wazahat bare baray liye wali wala"
    " mujhe meri mera mere apni apne ho gayi gaya tha thi yeh ye woh wo kab kyun kyu kitni kitne"
    " kar kuch koi sirf hadees hadeeth ahadees doosri dusri pehli matlab samjhao aap tum huqooq"
    " chahiye sakta sakte sakti hota hoti namaz roza walidain jhoot sach bolna samjha samjhaen samjhaiye"
    " samjhado asaan aasan alfaaz alfaz lafzon tafseel wazahat kardo krdo krdein kro krden dobara phir zara"
    " isko isay usko uski iski unki inki inko sawal jawab zaban zubaan zuban tarah agli achi achhi farmaya"
    " batado dikhado sunao sunado yani mafhoom tashreeh".split()
)
# How users call the languages of the answers.
_CALLED = {
    "en": word_set("english inglish angrezi angreji انگلش انگریزی इंग्लिश इंगलिश अंग्रेजी अंग्रेज़ी الإنجليزية"),
    "ur": word_set("urdu اردو उर्दू उर्दु الأردية"),
    "hi": word_set("hindi ہندی हिंदी हिन्दी الهندية"),
    "ar": word_set("arabic arbi عربی अरबी العربية"),
}
_ROMAN = word_set("roman رومن रोमन")
_WITH_IN = {word: code for code, words in _CALLED.items() for w in words if w.startswith("ال") for word in (f"ب{w}",)}
LANGUAGE_WORDS = frozenset().union(*_CALLED.values(), _ROMAN, _WITH_IN)
_IN_AFTER = word_set("mein main mai me men may ma mn میں में मे")
_IN_BEFORE = word_set("in into to")
_BETWEEN = word_set("simple easy plain pure proper good asaan zaban zubaan zuban language زبان ज़बान भाषा very the") | _ROMAN
_NAMES_A_WORD = word_set("called call word spell spelled pronounce")


def script_of(text: str) -> str:
    """The dominant script: arabic, devanagari or latin."""
    counts = {
        "arabic": len(_ARABIC_SCRIPT.findall(text)),
        "devanagari": len(_DEVANAGARI.findall(text)),
        "latin": len(_LATIN.findall(text)),
    }
    return max(counts, key=lambda name: counts[name]) if any(counts.values()) else "latin"


def detect_language(text: str) -> str:
    script = script_of(text)
    if script == "devanagari":
        return "hi"
    if script == "arabic":
        return "ur" if _URDU_LETTERS.search(text) else "ar"
    words = set(re.findall(r"[a-z]+", text.lower()))
    if words & _ROMAN_URDU:
        return "roman_ur"
    # "chauthi hadith" is Roman Urdu, "fourth hadith" is English.
    return "roman_ur" if any(ordinal(word) and word not in _ENGLISH_PLACES for word in words) else "en"


_ENGLISH_PLACES = word_set(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth last final"
)
_SAYS_NO_LANGUAGE = word_set("hadith hadees hadis number no nambar explain question answer ok okay please plz and")


def says_no_language(text: str) -> bool:
    """True for "hadith 4" or "explain 2": such a message goes on in the language used before."""
    return all(word.isdigit() or word in _SAYS_NO_LANGUAGE for word in words_of(text))


def requested_language(text: str, alone: bool = False) -> str | None:
    """The language that the user asks for, as in "explain it in English" or "Roman Urdu mein karo".

    `alone` means that the message asks for nothing else, so the bare name of a language is enough.
    """
    words = words_of(text)
    if _NAMES_A_WORD & set(words):  # "What is patience called in Arabic?"
        return None
    for place, word in enumerate(words):
        if word in _WITH_IN:
            return _WITH_IN[word]
        code = next((code for code, names in _CALLED.items() if word in names), None)
        code = "ur" if code is None and word in _ROMAN else code
        if code is None:
            continue
        before = [w for w in words[:place] if w not in _BETWEEN]
        after = [w for w in words[place + 1 :] if w not in _BETWEEN and w not in LANGUAGE_WORDS]
        wanted = bool(before and before[-1] in _IN_BEFORE) or bool(after and after[0] in _IN_AFTER)
        if wanted or alone:
            near = words[max(0, place - 1) : place + 2]
            return "roman_ur" if code == "ur" and _ROMAN & set(near) else code
    return None


def expected_script(language: str) -> str:
    return {"ur": "arabic", "ar": "arabic", "hi": "devanagari"}.get(language, "latin")


def written_language(language: str) -> str:
    """Roman Urdu answers are written and checked in Urdu script, and put into Latin letters last."""
    return "ur" if language == "roman_ur" else language


_SCRIPT_NAMES = {"arabic": "ARABIC", "devanagari": "DEVANAGARI", "latin": "LATIN"}
_EVERYWHERE = "ﷺﷻ"  # honorifics that every language uses
_NOT_IN_ARABIC = frozenset("ٹڈڑںےۓھگچپژ")
_SAME_LETTERS = {
    "ur": str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ"}),
    "ar": str.maketrans({"ی": "ي", "ک": "ك", "ہ": "ه"}),
}


def with_own_letters(text: str, language: str) -> str:
    """Urdu and Arabic have their own code points for letters that look the same."""
    return text.translate(_SAME_LETTERS.get(language, {}))


_WITH_DOT = {"क": "ق", "ख": "خ", "ग": "غ", "ज": "ز", "फ": "ف", "ड": "ڑ", "ढ": "ڑھ"}
_HINDI_LETTERS = {
    "क": "ک", "ख": "کھ", "ग": "گ", "घ": "گھ", "ङ": "ن", "च": "چ", "छ": "چھ", "ज": "ج", "झ": "جھ", "ञ": "ن",
    "ट": "ٹ", "ठ": "ٹھ", "ड": "ڈ", "ढ": "ڈھ", "ण": "ن", "त": "ت", "थ": "تھ", "द": "د", "ध": "دھ", "न": "ن",
    "प": "پ", "फ": "پھ", "ब": "ب", "भ": "بھ", "म": "م", "य": "ی", "र": "ر", "ल": "ل", "व": "و", "श": "ش",
    "ष": "ش", "स": "س", "ह": "ہ", "अ": "ا", "आ": "آ", "इ": "ا", "ई": "ای", "उ": "ا", "ऊ": "او", "ए": "ای",
    "ऐ": "ای", "ओ": "او", "औ": "او", "ा": "ا", "ी": "ی", "ू": "و", "े": "ی", "ै": "ی", "ो": "و", "ौ": "و",
    "ं": "ن", "ँ": "ن",
}  # fmt: skip
_AT_THE_END = {"े": "ے", "ै": "ے", "ं": "ں", "ँ": "ں"}
_AFTER_A_VOWEL = {"ई": "ئی", "ए": "ئے", "ओ": "ؤ"}


def in_urdu_letters(word: str) -> str:
    """A word with Hindi letters in it, spelled in Urdu: "मत" is "مت". Short vowels are not written.

    Urdu has several letters for one sound, so look the result up before using it.
    """
    word = unicodedata.normalize("NFD", word)
    for letter, urdu in _WITH_DOT.items():
        word = word.replace(letter + "\u093c", urdu)
    word = unicodedata.normalize("NFC", word)
    last = len(word) - 1
    letters = [
        _AT_THE_END[c] if n == last and c in _AT_THE_END
        else _AFTER_A_VOWEL[c] if n and c in _AFTER_A_VOWEL
        else _HINDI_LETTERS.get(c, "" if _DEVANAGARI.match(c) else c)
        for n, c in enumerate(word)
    ]  # fmt: skip
    return "".join(letters)


def foreign_words(text: str, language: str, allowed: str = "") -> list[str]:
    """Words with a letter of another script. Words that stand in `allowed` are fine."""
    own = (_SCRIPT_NAMES[expected_script(language)], "COMBINING", "MODIFIER")

    def is_foreign(letter: str) -> bool:
        if unicodedata.category(letter)[0] not in "LM" or letter in _EVERYWHERE:
            return False
        if language == "ar" and letter in _NOT_IN_ARABIC:
            return True
        return not unicodedata.name(letter, "").startswith(own)

    found = [word.strip(".,;:!?()[]\"'،؛؟۔“”‘’") for word in text.split() if any(map(is_foreign, word))]
    return [word for word in dict.fromkeys(found) if word.casefold() not in allowed.casefold()]


def in_script(text: str, language: str) -> str:
    """The text without words of another script, for a search that could not find them."""
    return " ".join(word for word in text.split() if not foreign_words(word, language))
