"""Citation numbers: dataset conversion, labels and reference parsing."""

import re
import unicodedata
from dataclasses import dataclass

COLLECTION_NAMES = {
    "bukhari": "Sahih al-Bukhari",
    "muslim": "Sahih Muslim",
    "abudawud": "Sunan Abi Dawud",
    "tirmidhi": "Jami at-Tirmidhi",
    "nasai": "Sunan an-Nasai",
    "ibnmajah": "Sunan Ibn Majah",
}

_ALIASES = {
    "bukhari": r"bu[kq]h?aa?r[iy]|bokhari|بخاری|بخاري|बुख़ारी|बुख़ारी|बुखारी",
    "muslim": r"muslim|مسلم|मुस्लिम",
    "abudawud": r"ab[uoi]\s*-?\s*d[aā]w?[ou]{0,2}w?[uo]?d|[اأ]بو\s*دا[وؤ]?[وؤ]?د|[اأ]بی\s*داود|अबू\s*दाऊद",
    "tirmidhi": r"tirmi[dz]h?i|tirmizee|ترمذی|ترمذي|तिर्मिज़ी|तिर्मिज़ी|तिरमिज़ी",
    "nasai": r"nas[a']*[iy]|nisai|نسائی|نسائي|नसाई",
    "ibnmajah": r"ibn-?e?\s*-?\s*maja?h?|ابن\s*ماج[ہه]|इब्न\s*माजा",
}
_PREFIX = r"(?:(?:sahih|saheeh|sunan|jami'?|صحیح|صحيح|سنن|جامع|सहीह|सुनन)\s+)?(?:(?:al|at|an)[\s-]+|ال)?"
_FILLER = (
    r"(?:\s|[#:,.،\-]|\b(?:hadees|hadith|hadis|hadeeth|number|num|no|ki|ka|sharif|shareef|hadith's)\b"
    r"|شریف|نمبر|حدیث|حديث|رقم|کی|کا|हदीस|नंबर|नम्बर|की)*"
)
_NUMBER = r"(?P<number>\d+(?:\.\d+)?)(?:(?P<suffix>[a-z])(?![a-z])|\s(?P<spaced>[b-z])(?=\s*[?.!]*\s*$))?(?![\w])"
_REFERENCES = [
    (name, re.compile(rf"(?<!\w){_PREFIX}(?:{alias})(?!\w){_FILLER}{_NUMBER}", re.IGNORECASE))
    for name, alias in _ALIASES.items()
]


@dataclass(frozen=True)
class Reference:
    collection: str
    base: str
    suffix: str | None = None

    @property
    def label(self) -> str:
        return f"{COLLECTION_NAMES[self.collection]} {self.base}{self.suffix or ''}"


@dataclass(frozen=True)
class ParsedReferences:
    references: list[Reference]
    remainder: str


def muslim_citation(arabic_number: str | None) -> tuple[str | None, str | None]:
    """Convert "2564.01" to ("2564", "a"). A number without decimals has no letter."""
    if not arabic_number:
        return None, None
    base, _, fraction = str(arabic_number).partition(".")
    if not fraction:
        return base, None
    position = int(fraction)
    if len(fraction) != 2 or not 1 <= position <= 26:
        raise ValueError(f"unexpected Muslim number {arabic_number!r}")
    return base, chr(ord("a") + position - 1)


def citation_label(collection: str, base: str | None, suffix: str | None, number: str) -> str:
    name = COLLECTION_NAMES[collection]
    if base is None:
        return f"{name}, citation number unavailable (dataset no. {number})"
    return f"{name} {base}{suffix or ''}"


def ascii_digits(text: str) -> str:
    """Turn Arabic, Persian/Urdu and Devanagari digits into 0-9."""
    return "".join(
        str(unicodedata.digit(char)) if char.isdigit() and not char.isascii() else char
        for char in text
    )


def parse_citation(collection: str, citation: str) -> Reference | None:
    """Parse the citation part alone, such as "2564a" or "402.2"."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-z])?", ascii_digits(citation).strip().lower())
    if collection not in COLLECTION_NAMES or not match:
        return None
    return _build(collection, match[1], match[2])


def _build(collection: str, number: str, suffix: str | None) -> Reference:
    if collection == "muslim" and re.fullmatch(r"\d+\.\d{2}", number) and not suffix:
        try:
            base, letter = muslim_citation(number)
        except ValueError:
            return Reference(collection, number)
        return Reference(collection, base or number, letter)
    return Reference(collection, number, suffix.lower() if suffix else None)


def parse_references(text: str) -> ParsedReferences:
    """Find explicit references such as "Sahih Muslim 2564a" in free text."""
    remaining = ascii_digits(unicodedata.normalize("NFC", text))
    found: list[tuple[int, Reference]] = []
    for collection, pattern in _REFERENCES:
        for match in pattern.finditer(remaining):
            suffix = match["suffix"] or match["spaced"]
            found.append((match.start(), _build(collection, match["number"], suffix)))
        remaining = pattern.sub(lambda m: " " * len(m[0]), remaining)
    ordered = [reference for _, reference in sorted(found, key=lambda item: item[0])]
    return ParsedReferences(list(dict.fromkeys(ordered)), " ".join(remaining.split()))
