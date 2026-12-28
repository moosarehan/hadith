"""Hybrid search: keyword + semantic, fused with RRF, then reranked."""

import asyncio
import logging
import re
import time
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import zip_longest

from qdrant_client.common.client_exceptions import QdrantException
from qdrant_client.http.exceptions import ApiException

from app.config import Settings
from app.db.hadith_store import HadithStore
from app.errors import AppError
from app.notices import source_rank
from app.retrieval.embeddings import Embedder
from app.retrieval.filters import Search, SearchFilters, SearchQueries
from app.retrieval.fusion import diversify, group_near_duplicates, reciprocal_rank_fusion
from app.retrieval.keyword import keyword_search
from app.retrieval.reranker import MAX_PASSAGES, Reranker
from app.retrieval.vector import VectorSearch

logger = logging.getLogger(__name__)
COMPARED = 3  # for every hadith that is reranked so many found ones are compared, to leave the repeats out
MOST_OTHERS = 150  # hadiths of the extra searches; no more than a third of them can be used


@dataclass(frozen=True)
class RetrievalResult:
    hadith_ids: list[str]
    semantic_available: bool
    other_ids: tuple[str, ...] = ()  # those of hadith_ids that only the extra searches found


@dataclass(frozen=True)
class Found:
    lists: list[list[list[str]]]  # for every search its rankings
    semantic: bool


class HybridRetriever:
    def __init__(
        self,
        store: HadithStore,
        embedder: Embedder,
        index: VectorSearch,
        reranker: Reranker,
        settings: Settings,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._index = index
        self._reranker = reranker
        self._settings = settings

    async def warm(self) -> None:
        """Use everything that a search needs once."""
        await asyncio.gather(
            asyncio.to_thread(self._store.warm_up), asyncio.to_thread(self._index.warm_up)
        )
        if self._index.available and self._settings.embedding_provider == "local":
            await self._embedder.embed_queries(["warm up"])

    async def search(self, queries: SearchQueries, filters: SearchFilters) -> RetrievalResult:
        if not filters.collections:
            return RetrievalResult([], True)
        started = time.perf_counter()
        searches = [queries.question(), *queries.sides()]
        found = await self._lists(searches, filters)
        ended = time.perf_counter()
        # Fusion prefers what many lists have. A hadith that is the very best in one language would
        # often drop out, so the first of every list of the question itself keeps its place.
        first = [ranked[0] for ranked in found.lists[0] if ranked]
        fused = reciprocal_rank_fusion([ranked for lists in found.lists for ranked in lists], self._settings.rrf_k)
        most = self._settings.rerank_candidates
        # The same report from six books would take the places of five others.
        candidates = await self._varied(list(dict.fromkeys(first + [i for i, _ in fused]))[: most * COMPARED])
        ranked = await self.rerank(queries.meaning or queries.en, candidates[:most])
        # The reranker prefers hadiths that sound like the question. The searches of their own bring what is
        # said about it in other words, so both take turns.
        other = self._in_turns(queries, searches[1:], found.lists[1:])[:MOST_OTHERS]
        turns = dict.fromkeys(i for pair in zip_longest(other, ranked) for i in pair if i is not None)
        # A report from Tirmidhi that Bukhari has too is taken from Bukhari.
        better = await asyncio.to_thread(self._better_sources, list(turns))
        size = self._settings.retrieval_top_k + self._settings.retrieval_more
        chosen = (await self._varied(list(dict.fromkeys(better.get(i, i) for i in turns))))[:size]
        main = {better.get(i, i) for i in ranked[: self._settings.retrieval_top_k]}
        logger.info("search found=%.2fs ordered=%.2fs", ended - started, time.perf_counter() - ended)
        return RetrievalResult(chosen, found.semantic, tuple(i for i in chosen if i not in main))

    async def _varied(self, ranked: list[str]) -> list[str]:
        return diversify(ranked, await asyncio.to_thread(self.same_reports, ranked))

    def same_reports(self, hadith_ids: Sequence[str]) -> list[list[str]]:
        """Groups of the same report, also if one of them tells more around it or words it differently.

        In the given order.
        """
        alike = self._index.alike(hadith_ids, self._settings.same_meaning_threshold)
        containing = self._store.containing(hadith_ids)
        retold = self._store.retold(hadith_ids)
        near = {i: {*alike.get(i, ()), *containing.get(i, ()), *retold.get(i, ())} for i in hadith_ids}
        return self._groups(hadith_ids, near)

    def _groups(self, hadith_ids: Sequence[str], alike: Mapping[str, Collection[str]]) -> list[list[str]]:
        texts = self._store.comparison_texts(hadith_ids)
        return group_near_duplicates(texts, self._settings.near_duplicate_threshold, alike)

    def _better_sources(self, found: list[str]) -> dict[str, str]:
        """For a report from a weaker source the same report from the best one: Bukhari for Tirmidhi."""
        # Not with a report that tells more: that would put a long story in the place of a short answer.
        alike = self._index.alike(found, self._settings.same_meaning_threshold)
        repeated = [group for group in self._groups(found, alike) if len(group) > 1]
        kinds = self._store.authenticity([i for group in repeated for i in group])
        rank = {i: source_rank(kind) for i, kind in kinds.items()}
        best = {i: min(group, key=rank.__getitem__) for group in repeated for i in group}
        return {i: other for i, other in best.items() if rank[other] < rank[i]}

    def _in_turns(
        self, queries: SearchQueries, searches: Sequence[Search], found: Sequence[Sequence[Sequence[str]]]
    ) -> list[str]:
        """The best hadith of every extra search, then every second best, and so on."""
        rankings = []
        for search, lists in zip(searches, found, strict=True):
            fused = reciprocal_rank_fusion(lists, self._settings.rrf_k)
            ranked = [i for i, _ in fused[: self._settings.retrieval_more]]
            rankings += [ranked[::2], ranked[1::2]] if queries.twice(search) else [ranked]
        turns = zip_longest(*rankings)
        return list(dict.fromkeys(i for turn in turns for i in turn if i is not None))

    async def _lists(self, searches: Sequence[Search], filters: SearchFilters) -> Found:
        """The rankings of every search: one for each of its texts by words, and one by meaning."""
        flat = [pair for search in searches for pair in search]
        keyword, semantic = await asyncio.gather(self._keyword(flat, filters), self._semantic(flat, filters))
        lists = []
        for search in searches:
            own = [keyword.pop(0) for _ in search]
            lists.append(own + ([semantic.pop(0) for _ in search] if semantic else []))
        return Found(lists, semantic is not None)

    async def keyword_lists(self, queries: SearchQueries, filters: SearchFilters) -> list[list[str]]:
        return await self._keyword(queries.question(), filters)

    async def semantic_lists(self, queries: SearchQueries, filters: SearchFilters) -> list[list[str]] | None:
        """None when semantic search is unavailable."""
        return await self._semantic(queries.question(), filters)

    async def _keyword(
        self, searches: Sequence[tuple[str, str]], filters: SearchFilters
    ) -> list[list[str]]:
        limit = self._settings.candidates_per_list
        jobs = [
            asyncio.to_thread(keyword_search, self._store, text, lang, filters, limit)
            for text, lang in searches
        ]
        return self._own_content(await asyncio.gather(*jobs))

    async def _semantic(
        self, searches: Sequence[tuple[str, str]], filters: SearchFilters
    ) -> list[list[str]] | None:
        """One embedding request, then one Qdrant search for each (text, language)."""
        if not self._index.available:
            return None  # nothing to compare with, so do not spend an embedding call
        try:
            vectors = await self._embedder.embed_queries([text for text, _ in searches])
            limit = self._settings.candidates_per_list
            jobs = [
                self._index.search(vector, lang, filters, limit)
                for (_, lang), vector in zip(searches, vectors, strict=True)
            ]
            return self._own_content(await asyncio.gather(*jobs))
        except (AppError, QdrantException, ApiException, OSError) as exc:
            logger.warning("semantic search unavailable: %s", type(exc).__name__)
            return None

    def _own_content(self, rankings: Sequence[Sequence[str]]) -> list[list[str]]:
        """Without the hadiths that only say that another one was also narrated differently."""
        pointers = self._store.pointers
        return [[i for i in ranked if i not in pointers] for ranked in rankings]

    async def rerank(self, query: str, hadith_ids: list[str]) -> list[str]:
        """Score each hadith by its best chunk. Without scores, keep the given order."""
        if not hadith_ids:
            return []
        if self._reranker.one_passage:
            chunks = await asyncio.to_thread(self._best_passages, query, hadith_ids)
        else:
            chunks = (await asyncio.to_thread(self._store.search_chunks, hadith_ids))[:MAX_PASSAGES]
        scores = await self._reranker.score(query, [text for _, text in chunks])
        if scores is None:
            return hadith_ids
        best: dict[str, float] = {}
        for (hadith_id, _), score in zip(chunks, scores, strict=True):
            best[hadith_id] = max(score, best.get(hadith_id, float("-inf")))
        return sorted(hadith_ids, key=lambda i: -best.get(i, float("-inf")))

    def _best_passages(self, query: str, hadith_ids: list[str]) -> list[tuple[str, str]]:
        """Of each hadith the English passage that shares the most words with the question."""
        wanted = _stems(query)
        best: dict[str, tuple[int, str]] = {}
        for hadith_id, text in self._store.search_chunks(hadith_ids, "en"):
            shared = len(wanted & _stems(text))
            if hadith_id not in best or shared > best[hadith_id][0]:
                best[hadith_id] = (shared, text)
        return [(hadith_id, text) for hadith_id, (_, text) in best.items()]


def _stems(text: str) -> set[str]:
    return {word[:5] for word in re.findall(r"[a-z]{4,}", text.lower())}

