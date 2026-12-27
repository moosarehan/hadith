"""Reports that only point at another one: "This hadith has been narrated with the same chain."

The collections list every chain of narrators as a hadith of its own. Such an entry tells a reader nothing by
itself, and a search easily takes it for something else: "Amr said: In the rights (of the people)" is about a
judgment, not about the rights of anybody.
"""

import re
import sqlite3

# "The Prophet said: Do not buy unripe fruit. A hadith like this was reported by Ibn Umar" tells something by
# itself. "This hadith was reported by Qurra, but he said: towards us" is only a part of another one.
WORDS_BEFORE = 3
WORDS_IN_ALL = 15

_REMARK = re.compile(
    r"\[[^\]]*\]|\babu ['`’]?[ei]i?sa said\b.*|\bthis hadith is (?:\w+ )?(?:hasan|sahih|gharib|da'?if|weak)\b.*", re.I | re.S
)
_KIND = r"(?:a?hadith|tradition|narration|report|version)s?"
_POINTS = re.compile(
    rf"\b(?:this|a|an|same|similar|above|another|aforesaid|identical)\s+(?:\w+\s+)?{_KIND}\b"
    r"[^.]{0,60}\b(?:narrated|transmitted|reported|handed|related|mentioned|quoted|like|been|same|above|similar)\b"
    rf"|\b{_KIND}\s+(?:like|similar|(?:mentioned\s+)?above)\b|\bas\s+(?:narrated\s+)?above\b"
    rf"|\bsimilar(?:ly|\s+(?:{_KIND}|in\s+meaning|to\s+(?:this|that|it|the)))\b"
    rf"|\brest\s+of\s+(?:the|this)\s+{_KIND}|\b(?:same|another|other|different|through\s+a)\s+chains?\b"
    r"|\bto\s+the\s+same\s+effect\b|\bsame\s+as\s+above\b",
    re.I,
)
# "Of the hadiths narrated by Abu Huraira one is this: ..." begins a hadith of its own.
_ONE_OF_MANY = re.compile(r"\bone (?:of (?:them|which) )?(?:is|was) (?:this|that)\b", re.I)
_NUMBER = re.compile(r"\babove\s*\(No\.?\s*(\d+)\)", re.I)
_CHAIN = frozenset(
    "hadith hadiths ahadith tradition traditions narration narrations narrated narrator narrators report reports reported"
    " transmitted transmitter transmitters transmission version versions chain chains authority authorities same similar"
    " another different other above mentioned variation slight wording word words like handed down related through also"
    " following change addition additional difference rest mention effect meaning said says saying reads quoted recorded"
    " with without this that these those there been have has had was were from but not the and his her its him who whom"
    " which where when what whose for into upon they them their then some one two first second third several many"
    " messenger allah apostle prophet peace may pleased father son daughter grandfather brother abu ibn bin bint umm abd"
    " companion companions except only however between way manner part portion about it's is are be by of on in to as at an or no".split()
)


def only_points(text_en: str | None) -> bool:
    """Does the English text say little more than that another hadith was also narrated this way?"""
    text = _REMARK.sub(" ", text_en or "")
    if _ONE_OF_MANY.search(text):
        return False
    found = _POINTS.search(text)
    return bool(found) and _own(text[: found.start()]) < WORDS_BEFORE and _own(text) < WORDS_IN_ALL


def _own(text: str) -> int:
    """Words that tell something. A capital letter marks a name or the first word of a sentence."""
    words = re.findall(r"[A-Za-z][A-Za-z'`’-]*", text)
    return len({w.lower() for w in words if w[0].islower() and len(w) > 2} - _CHAIN)


def mark_pointers(db: sqlite3.Connection) -> int:
    """Fill the table pointers: which hadiths only point at another one, and at which (empty if unknown). Returns how many."""
    found: list[tuple[str, str]] = []
    last: dict[tuple[str, int | None], str] = {}  # the last hadith of the book that says something itself
    rows = db.execute(
        "SELECT hadith_id, collection, book_number, text_en FROM hadiths"
        " WHERE is_introduction = 0 ORDER BY collection, sort_key, hadith_id"
    ).fetchall()
    known = {hadith_id for hadith_id, *_ in rows}
    for hadith_id, collection, book, text in rows:
        if not only_points(text):
            last[collection, book] = hadith_id
            continue
        number = _NUMBER.search(text)
        named = f"{collection}:{number[1]}" if number else ""
        found.append((hadith_id, named if named in known else last.get((collection, book), "")))
    db.execute("DELETE FROM pointers")
    db.executemany("INSERT INTO pointers VALUES (?,?)", found)
    return len(found)
