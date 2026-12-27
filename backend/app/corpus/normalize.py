"""Search copies only. Displayed text never passes through this module."""

import re
import unicodedata

_HONORIFICS = re.compile("[\ufd40-\ufd4f\ufdfa\ufdfb\ufdfd-\ufdff\u0610-\u0614]")
_ENGLISH_HONORIFICS = re.compile(
    r"\((?:peace be upon him|p\.?b\.?u\.?h\.?|may peace be upon him|saws?)\)", re.IGNORECASE
)
_EMPTY_BRACKETS = re.compile(r"\(\s*\)")
_DIACRITICS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_ZERO_WIDTH = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
_ARABIC_FORMS = str.maketrans(
    {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ی": "ي", "ک": "ك", "ہ": "ه", "ة": "ه"}
)
_URDU_FORMS = str.maketrans(
    {"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ۀ": "ہ", "ة": "ہ", "ۃ": "ہ", "أ": "ا", "إ": "ا"}
)


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", _HONORIFICS.sub(" ", text))
    return _ZERO_WIDTH.sub("", text)


def normalize_arabic(text: str) -> str:
    return " ".join(_DIACRITICS.sub("", _clean(text)).translate(_ARABIC_FORMS).split())


def normalize_urdu(text: str) -> str:
    return " ".join(_DIACRITICS.sub("", _clean(text)).translate(_URDU_FORMS).split())


def normalize_english(text: str) -> str:
    text = _EMPTY_BRACKETS.sub(" ", _ENGLISH_HONORIFICS.sub(" ", _clean(text)))
    return " ".join(text.casefold().split())


def normalize(text: str, lang: str) -> str:
    return {"ar": normalize_arabic, "ur": normalize_urdu, "en": normalize_english}[lang](text)
