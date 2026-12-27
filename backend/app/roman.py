"""Which Urdu word may a word in Latin letters be?

Roman Urdu has no fixed spelling, but its consonants follow the Urdu letters. So every Urdu word
becomes a pattern that accepts all usual spellings of that word and no other word: "baghz" and
"bughz" are بغض, "bagh" is not.
"""

import re
from functools import lru_cache

_V = "[aeiou'’`]"  # a vowel, or the mark some people write for ع
_LONG = "[aeiouywv'’`]+"
_ASPIRATED = {
    "بھ": "bh+", "پھ": "(?:ph+|f+)", "تھ": "t?th+", "ٹھ": "t?th+", "جھ": "j?jh+", "چھ": "(?:ch+)+",
    "دھ": "d?dh+", "ڈھ": "d?dh+", "ڑھ": "(?:r+h*|d+h*)", "کھ": "k?kh+", "گھ": "g?gh+",
}  # fmt: skip
_LETTERS = {
    "ب": "b+", "پ": "p+", "ت": "t+", "ٹ": "t+", "ط": "t+", "ث": "(?:s+|th+)", "ج": "j+", "چ": "(?:ch+)+",
    "ح": "h+", "خ": "(?:kh+)+", "د": "d+", "ڈ": "d+", "ذ": "(?:z+h?|dh+|d+)", "ر": "r+", "ڑ": "(?:r+|d+)",
    "ز": "z+", "ژ": "(?:zh+|z+|j+)", "س": "s+", "ش": "(?:sh+)+", "ص": "s+", "ض": "(?:z+|dh+|d+)",
    "ظ": "(?:z+|dh+)", "غ": "(?:gh+)+", "ف": "(?:f+|ph+)", "ق": "(?:q+|k+)", "ک": "(?:c?k+|c+|q+)",
    "گ": "g+", "ل": "l+", "م": "m+", "ن": "n+", "ں": "n*", "ۃ": "[th]?",
}  # fmt: skip
_SAME = str.maketrans(
    {"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ۀ": "ہ", "ۂ": "ہ", "ة": "ۃ", "أ": "ا", "إ": "ا", "ٱ": "ا"}
    | {"آ": "ا", "ؤ": "و", "ۓ": "ے"}
)


@lru_cache(maxsize=4096)
def _pattern(word: str, loose: bool) -> re.Pattern[str]:
    """Every usual Latin spelling of one Urdu word. Long vowels are written, so they must be there."""
    word = word.translate(_SAME)
    parts: list[str] = []
    position, last = 0, len(word) - 1
    while position <= last:
        letter, pair = word[position], word[position : position + 2]
        start = position == 0
        if pair in _ASPIRATED:
            parts.append(_ASPIRATED[pair] + (f"{_V}*" if position + 1 < last else ""))
            position += 2
            continue
        end = position == last
        position += 1
        if letter in _LETTERS:
            sound = _LETTERS[letter]
            if letter == "ن" and pair[1:] in ("ب", "پ"):
                sound = "[nm]+"  # منبر is "mimbar" to most people
            elif loose and letter == "ن" and position > 1 and word[position - 2] in "اوی" and not end:
                sound = "n*"  # مونچھیں is often "moochein"
            parts.append(sound + ("" if end else f"{_V}*"))
            if letter == "خ" and pair[1:] == "و" and position < last:
                parts.append(f"[wvo]?{_V}*")  # the و in خواہش is often left out
                position += 1
        elif start and pair in ("ای", "او", "عی", "عا") and not end:
            parts.append(_LONG + ("h?" if position == last else ""))  # ایک is "aik" or "ek"
            position += 1
        elif start and pair == "ال" and len(word) > 3:
            parts.append(f"{_V}*(?:l+|(?=[tdrzsn]))-?{_V}*")  # السلام is "assalam"
            position += 1
        elif letter == "ا" and not start and pair[1:] == "ل" and word[position - 2] != "ء":
            parts.append(f"{_V}+")  # عبداللہ is "Abdullah"
        elif letter == "ا" and not start and word[position - 2] == "ء":
            parts.append(f"{_V}*")  # ان شاء اللہ is often one word, "inshallah"
        elif letter == "ا" and not start:
            parts.append("['’`]*a+['’`]*" + ("h?" if end else ""))
        elif letter in "اع":
            parts.append(f"{_V}+" if start else "a*['’`]*" if end else f"{_V}*")
        elif letter == "و":
            parts.append(f"[wvou]{_LONG[:-1]}*" if start else f"{_V}*[ouwv]{_LONG[:-1]}*")
        elif letter == "ی" and start and not end:
            parts.append(f"[yie]{_LONG[:-1]}*")
        elif letter in "یے":
            parts.append(f"{_V}*[iey]{_LONG[:-1]}*" + ("h?" if end else ""))
        elif letter == "ہ":
            if start:
                parts.append(f"h+{_V}*")
            elif end:
                parts.append(f"(?:h+{_V}*|[aeiouy'’`]+h*)")
            else:
                parts.append(f"h*{_V}*")
        elif letter in "ئء":
            parts.append("[aeiouy'’`]*")
        elif letter == "ھ":
            parts.append(f"h?{_V}*")
        else:
            parts.append(re.escape(letter))
    return re.compile("".join(parts), re.IGNORECASE)


def spells(roman: str, urdu: str, loose: bool = False) -> bool:
    """Is `roman` a usual spelling of the Urdu word? `loose` also accepts a left out nasal n."""
    return bool(_pattern(urdu, loose).fullmatch(roman))
