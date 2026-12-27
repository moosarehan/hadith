"""Embed every chunk into Qdrant. Safe to stop and rerun: finished chunks are skipped."""

import asyncio
import sys
import time

import _bootstrap  # noqa: F401
import httpx

from app.config import get_settings
from app.db.hadith_store import HadithStore
from app.errors import AppError
from app.llm.nvidia import NvidiaHttp, RateLimiter
from app.retrieval.index import index_chunks, load_chunks
from app.runtime import make_embedder, make_index, make_qdrant


async def main() -> int:
    settings = get_settings()
    store = HadithStore(settings.hadith_db)
    chunks = load_chunks(store, settings.enabled_collections)
    try:
        client = make_qdrant(settings, timeout=60)
    except RuntimeError:
        print("Stopped: the local Qdrant folder is in use by another index run.")
        return 1
    where = settings.qdrant_folder or settings.qdrant_url
    started = time.monotonic()

    def report(done: int, total: int) -> None:
        print(f"\r{done}/{total} vectors, {time.monotonic() - started:.0f}s", end="", flush=True)

    try:
        async with httpx.AsyncClient() as http_client:
            limiter = RateLimiter(settings.nvidia_requests_per_minute)
            http = NvidiaHttp(http_client, settings.nvidia_api_key.get_secret_value(), limiter)
            embedder = make_embedder(settings, http)
            index = make_index(settings, client)
            added = await index_chunks(chunks, embedder, index, settings.embedding_batch_size, report)
    except AppError as exc:
        print(f"\nStopped: {exc.message} Finished work is saved; run this again to resume.")
        return 1
    except Exception as exc:  # Qdrant connection errors have several unrelated types
        print(f"\nStopped: {type(exc).__name__}. Check Qdrant at {where}; is another index run open?")
        return 1
    finally:
        await client.close()
        store.close()
    print(f"\ndone: {added} vectors added or updated")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
