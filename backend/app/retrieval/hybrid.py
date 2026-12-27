"""Hybrid search: keyword + semantic, fused with RRF, then reranked."""

import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import zip_longest

from qdrant_client.common.client_exceptions import QdrantException
from qdrant_client.http.exceptions import ApiException

from app.config import Settings
from app.db.hadith_store import HadithStore
from app.errors import AppError
from app.notices import source_rank
from app.retrieval.embeddings import Embedder
from app.retrieval.filters import SearchFilters, SearchQueries
from app.retrieval.fusion import diversify, group_near_duplicates, reciprocal_rank_fusion
from app.retrieval.keyword import keyword_search
from app.retrieval.reranker import MAX_PASSAGES, Reranker
from app.retrieval.vector import VectorSearch

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievalResult:
    hadith_ids: list[str]
    semantic_available: bool
    other_ids: tuple[str, ...] = ()  # those of hadith_ids that only the extra searches found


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
        keyword, semantic, other = await asyncio.gather(
            self.keyword_lists(queries, filters),
            self.semantic_lists(queries, filters),
            self.other_sides(queries, filters),
        )
        found = time.perf_counter()
        lists = keyword + (semantic or [])
        fused = [i for i, _ in reciprocal_rank_fusion(lists, self._settings.rrf_k)]
        # Fusion prefers what many lists have. A hadith that is the very best in one language would
        # often drop out, so the first of every list keeps its place.
        first = [ranked[0] for ranked in lists if ranked]
        candidates = list(dict.fromkeys(first + fused))[: self._settings.rerank_candidates]
        ranked = await self.rerank(queries.en, candidates)
        ordered = (await self._varied(ranked))[: self._settings.retrieval_top_k]
        # Of the same report only one is shown first, and that may be from Tirmidhi although Bukhari has it
        # too. Both are kept, since a similar report can still say something else.
        better = await asyncio.to_thread(self._better_sources, list(dict.fromkeys(ranked + other)))
        ordered = _with_better(ordered, better)
        # The main search keeps its places, so the extra searches can only add to it.
        extra = await self._varied(ordered + [i for i in other if i not in ordered])
        size = self._settings.retrieval_top_k + self._settings.retrieval_more
        added = [i for i in _with_better(extra, better) if i not in ordered][: max(size - len(ordered), 0)]
        ended = time.perf_counter()
        logger.info("search found=%.2fs ordered=%.2fs", found - started, ended - found)
        return RetrievalResult(ordered + added, semantic is not None, tuple(added))

    async def _varied(self, ranked: list[str]) -> list[str]:
        texts = await asyncio.to_thread(self._store.comparison_texts, ranked)
        return diversify(ranked, group_near_duplicates(texts, self._settings.near_duplicate_threshold))

    def _better_sources(self, found: list[str]) -> dict[str, str]:
        """For a report from a weaker source the same report from the best one: Bukhari for Tirmidhi."""
        groups = group_near_duplicates(
            self._store.comparison_texts(found), self._settings.near_duplicate_threshold
        )
        rank = {h.hadith_id: source_rank(h) for h in self._store.get_many(found)}
        best = {i: min(group, key=rank.__getitem__) for group in groups for i in group}
        return {i: other for i, other in best.items() if rank[other] < rank[i]}

    async def other_sides(self, queries: SearchQueries, filters: SearchFilters) -> list[str]:
        """The best hadith of every extra search, then every second best, and so on."""
        searches = queries.sides()
        if not searches:
            return []
        flat = [pair for search in searches for pair in search]
        keyword, semantic = await asyncio.gather(
            self._keyword(flat, filters), self._semantic(flat, filters)
        )
        rankings = []
        for search in searches:
            lists = [keyword.pop(0) for _ in search]
            lists += [semantic.pop(0) for _ in search] if semantic else []
            fused = reciprocal_rank_fusion(lists, self._settings.rrf_k)
            ranked = [i for i, _ in fused[: self._settings.retrieval_more]]
            rankings += [ranked[::2], ranked[1::2]] if queries.twice(search) else [ranked]
        turns = zip_longest(*rankings)
        return list(dict.fromkeys(i for turn in turns for i in turn if i is not None))

    async def keyword_lists(
        self, queries: SearchQueries, filters: SearchFilters
    ) -> list[list[str]]:
        return await self._keyword(queries.question(), filters)

    async def semantic_lists(
        self, queries: SearchQueries, filters: SearchFilters
    ) -> list[list[str]] | None:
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
        chunks = (await asyncio.to_thread(self._store.search_chunks, hadith_ids))[:MAX_PASSAGES]
        scores = await self._reranker.score(query, [text for _, text in chunks])
        if scores is None:
            return hadith_ids
        best: dict[str, float] = {}
        for (hadith_id, _), score in zip(chunks, scores, strict=True):
            best[hadith_id] = max(score, best.get(hadith_id, float("-inf")))
        return sorted(hadith_ids, key=lambda i: -best.get(i, float("-inf")))


def _with_better(hadith_ids: list[str], better: dict[str, str]) -> list[str]:
    return list(dict.fromkeys(j for i in hadith_ids for j in (i, better.get(i)) if j))
