"""What the parallel texts say about single words. Built once, when the database is built.

The same hadith in Urdu and English shows what an Urdu word means: جمائی stands where the English
says "yawning". The router needs that to tell Roman Urdu words apart that are spelled alike.
"""

import math
import re
import sqlite3
from collections import Counter

from app.corpus.normalize import normalize
from app.roman import spells

FEWEST = 3  # a word in fewer hadiths says too little, and is often a slip in the source
SAMPLE = 200
MEANINGS = 2
# Shares of the hadiths with the Urdu word, and how much rarer the English word is elsewhere.
_SHARE, _LIFT = 0.25, 4.0
_ENGLISH = re.compile(r"[a-z]{3,}")
_WHOLE = re.compile(r"[^\W\d_]+(?:['’`-][^\W\d_]+)*")  # 'Abdi-l-Harith is one word
_LAST_WORD = re.compile(r"(?:^|\s)([a-z]+)\s*$")


def build_word_list(db: sqlite3.Connection) -> tuple[int, int]:
    """Fill urdu_words and cut_translations. Returns how many rows each of them got."""
    urdu: dict[str, list[str]] = {}
    english: dict[str, set[str]] = {}
    spread: Counter[str] = Counter()  # in how many hadiths each word occurs
    whole: Counter[str] = Counter()
    endings = []
    for hadith_id, en, ur in db.execute("SELECT hadith_id, text_en, text_ur FROM hadiths"):
        if en:
            english[hadith_id] = set(_ENGLISH.findall(en.lower()))
            spread.update(english[hadith_id])
            whole.update(_WHOLE.findall(en.lower()))
            if last := _LAST_WORD.search(en):
                endings.append((hadith_id, last[1]))
        if ur:
            for word in set(re.findall(r"\w+", normalize(ur, "ur"))):
                urdu.setdefault(word, []).append(hadith_id)
    rows = []
    for word, ids in urdu.items():
        if len(ids) >= FEWEST and not word.isdigit():
            step = max(1, len(ids) // SAMPLE)
            texts = [english[i] for i in ids[::step] if i in english]
            meanings = _meanings(texts, spread, len(english))
            if meanings and spells(meanings[0], word):
                meanings = []  # only a name in Latin letters: عمر is Umar, but also "age"
            rows.append((word, len(ids), ", ".join(meanings)))
    cut = [(hadith_id,) for hadith_id, word in endings if _is_cut(word, whole)]
    db.execute("DELETE FROM urdu_words")
    db.execute("DELETE FROM cut_translations")
    db.executemany("INSERT INTO urdu_words VALUES (?,?,?)", rows)
    db.executemany("INSERT INTO cut_translations VALUES (?)", cut)
    return len(rows), len(cut)


def _meanings(texts: list[set[str]], spread: Counter[str], total: int) -> list[str]:
    """The English words that stand in these hadiths far more often than in the others."""
    if len(texts) < 2:
        return []
    score = {}
    for word, count in Counter(word for text in texts for word in text).items():
        share = count / len(texts)
        lift = share / (spread[word] / total)
        if count > 1 and share >= _SHARE and lift >= _LIFT:
            score[word] = share * math.log(lift)
    return sorted(score, key=lambda word: (-score[word], word))[:MEANINGS]


def _is_cut(word: str, known: Counter[str]) -> bool:
    """A translation that stops inside a word ends in letters that no other text has as a word.

    The source drops the final full stop of every text, so the punctuation says nothing.
    """
    if known[word] > FEWEST:
        return False
    longer = sum(count for other, count in known.items() if other.startswith(word) and other != word)
    return longer >= 100 * known[word]
