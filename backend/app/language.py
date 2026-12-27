"""Languages and scripts of questions and answers. Deterministic, no LLM."""

import re
import unicodedata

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
    " chahiye sakta sakte sakti hota hoti namaz roza walidain jhoot sach bolna".split()
)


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
    return "roman_ur" if words & _ROMAN_URDU else "en"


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
