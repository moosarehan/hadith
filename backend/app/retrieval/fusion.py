"""Rank fusion and near-duplicate grouping. Pure functions."""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from types import MappingProxyType


def collapse(hadith_ids: Iterable[str], limit: int) -> list[str]:
    """Map chunk hits to parents, keeping each hadith's best rank."""
    return list(dict.fromkeys(hadith_ids))[:limit]


def reciprocal_rank_fusion(lists: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranked in lists:
        for rank, hadith_id in enumerate(ranked, start=1):
            scores[hadith_id] = scores.get(hadith_id, 0.0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def _shingles(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text)
    size = min(2, len(words))
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)} if words else set()


def group_near_duplicates(
    texts: dict[str, str], threshold: float, alike: Mapping[str, Collection[str]] = MappingProxyType({})
) -> list[list[str]]:
    """Group reports with strongly overlapping wording, or that `alike` calls the same. Input order is ranking order."""
    groups: list[tuple[set, list[str]]] = []
    for hadith_id, text in texts.items():
        shingles = _shingles(text)
        for leader, members in groups:
            union = len(leader | shingles)
            same = hadith_id in alike.get(members[0], ())
            if same or union and len(leader & shingles) / union >= threshold:
                members.append(hadith_id)
                break
        else:
            groups.append((shingles, [hadith_id]))
    return [members for _, members in groups]


def diversify(ranked: Sequence[str], groups: Sequence[Sequence[str]]) -> list[str]:
    """First one report from each group, then the repeats. Nothing is removed."""
    repeats = {hadith_id for group in groups for hadith_id in group[1:]}
    return [i for i in ranked if i not in repeats] + [i for i in ranked if i in repeats]
