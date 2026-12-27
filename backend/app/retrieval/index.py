"""Resumable vector indexing."""

import asyncio
import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.db.hadith_store import HadithStore
from app.retrieval.embeddings import Embedder
from app.retrieval.vector import VectorIndex, VectorPoint

ENGINE_VERSION = "1"
PARALLEL_BATCHES = 4
LENGTH_WINDOW = 1024


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    search_text: str
    payload: dict


def fingerprint(model: str, dimensions: int, text: str) -> str:
    key = "\n".join((model, ENGINE_VERSION, str(dimensions), text))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def load_chunks(store: HadithStore, collections: Sequence[str]) -> list[Chunk]:
    marks = ",".join("?" * len(collections))
    rows = store.connection().execute(
        "SELECT c.chunk_id, c.hadith_id, c.lang, c.search_text, h.collection, h.book_number,"
        " h.authenticity, h.is_introduction FROM chunks c JOIN hadiths h USING (hadith_id)"
        f" WHERE h.collection IN ({marks}) ORDER BY h.collection, h.sort_key, c.chunk_id",
        list(collections),
    )
    chunks = [
        Chunk(
            row["chunk_id"],
            row["search_text"],
            {
                "hadith_id": row["hadith_id"],
                "lang": row["lang"],
                "collection": row["collection"],
                "book_number": row["book_number"],
                "authenticity": row["authenticity"],
                "is_introduction": bool(row["is_introduction"]),
            },
        )
        for row in rows
    ]
    order = {name: place for place, name in enumerate(collections)}
    return sorted(chunks, key=lambda chunk: order[chunk.payload["collection"]])


async def index_chunks(
    chunks: Sequence[Chunk],
    embedder: Embedder,
    index: VectorIndex,
    batch_size: int,
    report: Callable[[int, int], None],
) -> int:
    """Embed only new or changed chunks. Every finished batch is saved, so a rerun resumes."""
    await index.ensure_collection()
    prints = {c.chunk_id: fingerprint(embedder.model, embedder.dimensions, c.search_text) for c in chunks}
    pending: list[Chunk] = []
    for start in range(0, len(chunks), 1000):
        part = chunks[start : start + 1000]
        existing = await index.fingerprints([c.chunk_id for c in part])
        pending += [c for c in part if existing.get(c.chunk_id) != prints[c.chunk_id]]
    done = len(chunks) - len(pending)
    # Batches of similar length need less padding. Sorting inside a window keeps the book order.
    pending = [
        chunk
        for start in range(0, len(pending), LENGTH_WINDOW)
        for chunk in sorted(pending[start : start + LENGTH_WINDOW], key=lambda c: len(c.search_text))
    ]
    report(done, len(chunks))

    async def run(batch: Sequence[Chunk]) -> int:
        vectors = await embedder.embed_passages([c.search_text for c in batch])
        await index.upsert(
            [
                VectorPoint(c.chunk_id, vector, {**c.payload, "fingerprint": prints[c.chunk_id]})
                for c, vector in zip(batch, vectors, strict=True)
            ]
        )
        return len(batch)

    batches = [pending[i : i + batch_size] for i in range(0, len(pending), batch_size)]
    for start in range(0, len(batches), PARALLEL_BATCHES):
        window = batches[start : start + PARALLEL_BATCHES]
        results = await asyncio.gather(*map(run, window), return_exceptions=True)
        done += sum(result for result in results if isinstance(result, int))
        report(done, len(chunks))
        failure = next((r for r in results if isinstance(r, BaseException)), None)
        if failure:
            raise failure
    return len(pending)
