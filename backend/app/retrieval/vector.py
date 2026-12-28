"""Qdrant access: vectors and ids only, never hadith text."""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from qdrant_client import AsyncQdrantClient, models

from app.retrieval.filters import SearchFilters
from app.retrieval.fusion import collapse

_POINT_NAMESPACE = uuid.UUID("5b8a5f0e-6f0c-4f55-9d0b-5f3b1f0b7a11")
CHUNKS_PER_HADITH = 3
_KEYWORD_FIELDS = ("hadith_id", "lang", "collection", "authenticity")


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(_POINT_NAMESPACE, chunk_id))


def collection_name(model: str, dimensions: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", model.lower()).strip("_")
    return f"hadith_{slug}_{dimensions}"


@dataclass(frozen=True)
class VectorPoint:
    chunk_id: str
    vector: list[float]
    payload: dict


class VectorSearch(Protocol):
    """What serving needs: a Qdrant server or the in-memory local file."""

    @property
    def available(self) -> bool: ...

    def warm_up(self) -> None: ...

    async def count(self, collections: Sequence[str]) -> int: ...

    async def search(
        self, vector: list[float], lang: str, filters: SearchFilters, limit: int
    ) -> list[str]: ...

    def alike(self, hadith_ids: Sequence[str], threshold: float) -> dict[str, set[str]]:
        """For each hadith those of the others whose English text means the same."""
        ...


class VectorIndex:
    available = True

    def __init__(self, client: AsyncQdrantClient, model: str, dimensions: int) -> None:
        self._client = client
        self._dimensions = dimensions
        self.name = collection_name(model, dimensions)

    def warm_up(self) -> None:
        """A Qdrant server looks after its own memory."""

    def alike(self, hadith_ids: Sequence[str], threshold: float) -> dict[str, set[str]]:
        """The vectors are on the server, so only the Arabic words are compared."""
        return {}

    async def ensure_collection(self) -> None:
        if not await self._client.collection_exists(self.name):
            await self._client.create_collection(
                self.name,
                vectors_config=models.VectorParams(
                    size=self._dimensions, distance=models.Distance.COSINE, on_disk=True
                ),
            )
        schema = models.PayloadSchemaType
        fields = {
            **dict.fromkeys(_KEYWORD_FIELDS, schema.KEYWORD),
            "book_number": schema.INTEGER,
            "is_introduction": schema.BOOL,
        }
        for field, field_type in fields.items():
            await self._client.create_payload_index(self.name, field, field_type)
        _speed_up_local_writes(self._client, self.name)

    async def fingerprints(self, chunk_ids: Sequence[str]) -> dict[str, str]:
        """chunk_id -> fingerprint for the points that already exist."""
        points = await self._client.retrieve(
            self.name,
            ids=[point_id(chunk_id) for chunk_id in chunk_ids],
            with_payload=["chunk_id", "fingerprint"],
        )
        return {p.payload["chunk_id"]: p.payload["fingerprint"] for p in points if p.payload}

    async def upsert(self, points: Sequence[VectorPoint]) -> None:
        await self._client.upsert(
            self.name,
            points=[
                models.PointStruct(
                    id=point_id(p.chunk_id),
                    vector=p.vector,
                    payload={**p.payload, "chunk_id": p.chunk_id},
                )
                for p in points
            ],
            wait=True,
        )

    async def count(self, collections: Sequence[str]) -> int:
        only = models.Filter(must=[_match_any("collection", collections)])
        return (await self._client.count(self.name, count_filter=only, exact=True)).count

    async def search(
        self, vector: list[float], lang: str, filters: SearchFilters, limit: int
    ) -> list[str]:
        if filters.books == ():
            return []  # Qdrant would read an empty "should" as no filter at all
        reply = await self._client.query_points(
            self.name,
            query=vector,
            query_filter=_to_qdrant(lang, filters),
            limit=limit * CHUNKS_PER_HADITH,
            with_payload=["hadith_id"],
        )
        return collapse((p.payload["hadith_id"] for p in reply.points if p.payload), limit)


def _speed_up_local_writes(client: AsyncQdrantClient, name: str) -> None:
    """Local file mode commits every point on its own, about one per second on a hard disk.

    With a write-ahead log the file stays consistent after a crash; at worst the last few points
    are embedded again. Qdrant offers no setting for this, so its SQLite connection is used.
    """
    collections = getattr(client._client, "collections", None)
    storage = collections[name].storage if collections else None
    if storage is not None:
        storage.storage.execute("PRAGMA journal_mode=WAL")
        storage.storage.execute("PRAGMA synchronous=NORMAL")


def _match(key: str, value: str | int | bool) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def _match_any(key: str, values: Sequence[str]) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchAny(any=list(values)))


def _to_qdrant(lang: str, filters: SearchFilters) -> models.Filter:
    must: list[models.Condition] = [
        _match("lang", lang),
        _match("is_introduction", False),
        _match_any("collection", filters.collections),
    ]
    must_not: list[models.Condition] = [_match("authenticity", "mawdu")]
    if filters.books is not None:
        pairs = [
            models.Filter(must=[_match("collection", name), _match("book_number", number)])
            for name, number in filters.books
        ]
        must.append(models.Filter(should=pairs))
    if filters.authenticity:
        must.append(_match_any("authenticity", filters.authenticity))
    if filters.excluded_ids:
        must_not.append(_match_any("hadith_id", filters.excluded_ids))
    return models.Filter(must=must, must_not=must_not)
