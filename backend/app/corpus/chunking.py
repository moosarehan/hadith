"""Split only very long texts, and only for search."""

import re

MAX_WORDS = 350
TARGET_WORDS = 300
OVERLAP_WORDS = 50
_SENTENCE_END = re.compile(r"[.!?؟۔][\"'”’)\]]*$")


def chunk_text(text: str) -> list[str]:
    """Return overlapping child chunks for text over MAX_WORDS, else the text itself."""
    words = text.split()
    if len(words) <= MAX_WORDS:
        return [text]
    chunks: list[str] = []
    start = 0
    while True:
        end = min(start + TARGET_WORDS, len(words))
        if end < len(words):
            end = _sentence_end(words, start + TARGET_WORDS // 2, end)
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            return chunks
        start = end - OVERLAP_WORDS


def _sentence_end(words: list[str], low: int, high: int) -> int:
    """Last sentence end in the second half of the window; else the hard limit."""
    for index in range(high, low, -1):
        if _SENTENCE_END.search(words[index - 1]):
            return index
    return high
