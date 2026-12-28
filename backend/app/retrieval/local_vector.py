"""Search over the Qdrant local file, held in memory.

Qdrant's own local mode evaluates filters point by point in Python, which takes seconds per
search at this corpus size. The file stays the store; numpy does the same filtering and scoring.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from qdrant_client import QdrantClient

from app.db.warm import read_ahead
from app.retrieval.filters import LANGS, SearchFilters
from app.retrieval.fusion import collapse
from app.retrieval.vector import CHUNKS_PER_HADITH, collection_name

logger = logging.getLogger(__name__)
_PAGE = 2000
_NO_BOOK = -1
SHORT = 2  # passages


@dataclass
class _Rows:
    """Points of one language, column by column."""

    vectors: list[np.ndarray] = field(default_factory=list)
    hadith_ids: list[str] = field(default_factory=list)
    collections: list[str] = field(default_factory=list)
    books: list[int] = field(default_factory=list)
    authenticity: list[str] = field(default_factory=list)
    introduction: list[bool] = field(default_factory=list)

    def add(self, vector: list[float], payload: dict) -> None:
        row = np.asarray(vector, dtype=np.float32)
        self.vectors.append(row / (np.linalg.norm(row) or 1.0))
        self.hadith_ids.append(payload["hadith_id"])
        self.collections.append(payload["collection"])
        book = payload["book_number"]
        self.books.append(_NO_BOOK if book is None else book)
        self.authenticity.append(payload["authenticity"])
        self.introduction.append(payload["is_introduction"])


class _Table:
    def __init__(self, rows: _Rows) -> None:
        self.matrix = np.stack(rows.vectors)
        self.hadith_ids = np.array(rows.hadith_ids)
        self.collections = np.array(rows.collections)
        self.books = np.array(rows.books)
        self.authenticity = np.array(rows.authenticity)
        self.rows_of: dict[str, list[int]] = {}
        for row, hadith_id in enumerate(rows.hadith_ids):
            self.rows_of.setdefault(hadith_id, []).append(row)
        self.searchable = ~np.array(rows.introduction) & (self.authenticity != "mawdu")

    def allowed(self, filters: SearchFilters) -> np.ndarray:
        mask = self.searchable & np.isin(self.collections, filters.collections)
        if filters.books is not None:
            in_books = np.zeros(len(mask), dtype=bool)
            for name, number in filters.books:
                in_books |= (self.collections == name) & (self.books == number)
            mask &= in_books
        if filters.authenticity:
            mask &= np.isin(self.authenticity, filters.authenticity)
        if filters.excluded_ids:
            mask &= ~np.isin(self.hadith_ids, filters.excluded_ids)
        return mask


class LocalVectorIndex:
    """A read-only snapshot. Restart the server to see vectors that were indexed later."""

    def __init__(self, tables: dict[str, _Table]) -> None:
        self._tables = tables

    @property
    def available(self) -> bool:
        return bool(self._tables)

    @classmethod
    def load(cls, path: Path, model: str, dimensions: int) -> "LocalVectorIndex":
        """Read everything, then close the file so that indexing can use it."""
        if not path.exists():
            return cls({})
        name = collection_name(model, dimensions)
        try:
            for stored in (path / "collection" / name).glob("storage.sqlite"):
                read_ahead(stored)
            client = QdrantClient(path=str(path))
        except RuntimeError:  # Qdrant's error when another process holds the folder
            logger.error("the local vector file is in use; keyword search only until restart")
            return cls({})
        rows = {lang: _Rows() for lang in LANGS}
        try:
            page = None
            while client.collection_exists(name):
                points, page = client.scroll(name, limit=_PAGE, offset=page, with_vectors=True)
                for point in points:
                    rows[point.payload["lang"]].add(point.vector, point.payload)
                if page is None:
                    break
        finally:
            client.close()
        return cls({lang: _Table(found) for lang, found in rows.items() if found.vectors})

    def warm_up(self) -> None:
        """Read every vector, which brings them back from the page file in order."""
        for table in self._tables.values():
            table.matrix.max()

    def alike(self, hadith_ids: Sequence[str], threshold: float) -> dict[str, set[str]]:
        table = self._tables.get("en")
        rows = [(i, table.rows_of.get(i, [])) for i in hadith_ids] if table else []
        # Parts of two long stories can sound the same although the stories do not.
        owners = [(i, row) for i, own in rows if len(own) <= SHORT for row in own]
        if table is None or not owners:
            return {}
        vectors = table.matrix[[row for _, row in owners]]
        found: dict[str, set[str]] = {}
        for a, b in zip(*np.nonzero(vectors @ vectors.T >= threshold), strict=True):
            if owners[a][0] != owners[b][0]:
                found.setdefault(owners[a][0], set()).add(owners[b][0])
        return found

    async def count(self, collections: Sequence[str]) -> int:
        return sum(
            int(np.isin(table.collections, collections).sum()) for table in self._tables.values()
        )

    async def search(
        self, vector: list[float], lang: str, filters: SearchFilters, limit: int
    ) -> list[str]:
        table = self._tables.get(lang)
        return await asyncio.to_thread(_search, table, vector, filters, limit) if table else []


def _search(table: _Table, vector: list[float], filters: SearchFilters, limit: int) -> list[str]:
    allowed = table.allowed(filters)
    scores = np.where(allowed, table.matrix @ np.asarray(vector, dtype=np.float32), -np.inf)
    best = np.argsort(-scores, kind="stable")[: min(limit * CHUNKS_PER_HADITH, int(allowed.sum()))]
    return collapse(table.hadith_ids[best].tolist(), limit)
