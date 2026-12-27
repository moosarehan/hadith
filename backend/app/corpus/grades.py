"""Rule-based grade mapping. Nothing here guesses: unknown stays unclassified."""

import re
from collections.abc import Iterable

ACCEPTED = {"sahih", "hasan"}
WEAK = {"daif", "very_daif"}

_MAWDU = re.compile(r"\b(?:mawdu|maudu|mawdoo|batil|fabricated)\b")
_VERY_DAIF = re.compile(r"\bvery\s+(?:daif|da'if|weak)\b")
_DAIF = re.compile(r"\b(?:daif|da'if|weak|munkar|shadh)\b")
_SAHIH = re.compile(r"\bsahih\b")
_HASAN = re.compile(r"\bhasan\b")
_NOT_PROPHETIC = re.compile(r"\b(?:maqtu|mauquf|mawquf|muquf)\b")


def classify_grade(raw: str) -> str:
    """Weak classes are tested first. Sahih precedes hasan so "Hasan Sahih" is sahih."""
    text = raw.casefold()
    rules = (
        ("mawdu", _MAWDU),
        ("very_daif", _VERY_DAIF),
        ("daif", _DAIF),
        ("sahih", _SAHIH),
        ("hasan", _HASAN),
    )
    return next((name for name, rule in rules if rule.search(text)), "unclassified")


def is_not_prophetic(raw: str) -> bool:
    """True for maqtu/mauquf: attributed to a Successor or Companion."""
    return bool(_NOT_PROPHETIC.search(raw.casefold()))


def compute_authenticity(
    collection: str, is_introduction: bool, grade_classes: Iterable[str]
) -> str:
    if collection in {"bukhari", "muslim"}:
        return "ungraded" if is_introduction else "sahih_by_collection"
    classes = set(grade_classes) - {"unclassified"}
    if not classes:
        return "ungraded"
    if "mawdu" in classes:
        return "mawdu"
    if classes & ACCEPTED and classes & WEAK:
        return "disputed"
    if classes & WEAK:
        return "daif"
    return "hasan" if "hasan" in classes else "sahih"
