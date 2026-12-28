"""Builds every service for the running app and reports readiness."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from qdrant_client import AsyncQdrantClient

from app.api.deps import Services
from app.auth.rate_limit import SlidingWindowLimiter
from app.auth.service import AuthService
from app.config import Settings
from app.db.app_db import AppDatabase
from app.db.hadith_store import HadithStore
from app.db.warm import KeepWarm
from app.errors import AppError
from app.graph.graph import build_graph
from app.graph.service import ChatService
from app.graph.state import GraphDeps
from app.llm.nvidia import NvidiaHttp, RateLimiter
from app.llm.provider import LlmClient, NvidiaChat
from app.llm.selection import load_choice
from app.retrieval.embeddings import Embedder, NvidiaEmbedder
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.local_embeddings import LocalEmbedder
from app.retrieval.local_reranker import LocalReranker
from app.retrieval.local_vector import LocalVectorIndex
from app.retrieval.reranker import NoReranker, NvidiaReranker, Reranker
from app.retrieval.vector import VectorIndex, VectorSearch

logger = logging.getLogger(__name__)
READINESS_TIMEOUT = 3.0


def make_embedder(settings: Settings, http: NvidiaHttp) -> Embedder:
    if settings.embedding_provider == "local":
        return LocalEmbedder(
            settings.embedding_folder,
            settings.embedding_model,
            settings.embedding_dimensions,
            settings.embedding_threads,
        )
    return NvidiaEmbedder(
        http, settings.nvidia_base_url, settings.embedding_model, settings.embedding_dimensions
    )


def make_reranker(settings: Settings, http: NvidiaHttp) -> Reranker:
    if settings.reranker == "none":
        return NoReranker()
    if settings.reranker == "local":
        return LocalReranker(settings.reranker_folder, settings.embedding_threads)
    return NvidiaReranker(http, settings.nvidia_rerank_base_url, settings.reranker_model)


def make_qdrant(settings: Settings, timeout: int) -> AsyncQdrantClient:
    if settings.qdrant_folder:
        return AsyncQdrantClient(path=str(settings.qdrant_folder))
    return AsyncQdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key.get_secret_value() or None,
        timeout=timeout,
        check_compatibility=False,
    )


def make_index(settings: Settings, client: AsyncQdrantClient) -> VectorIndex:
    return VectorIndex(client, settings.embedding_model, settings.embedding_dimensions)


@asynccontextmanager
async def open_vector_search(settings: Settings) -> AsyncIterator[VectorSearch]:
    """The search side. Indexing uses make_qdrant and make_index directly."""
    if settings.qdrant_folder:
        yield await asyncio.to_thread(
            LocalVectorIndex.load,
            settings.qdrant_folder,
            settings.embedding_model,
            settings.embedding_dimensions,
        )
        return
    client = make_qdrant(settings, timeout=5)
    try:
        yield make_index(settings, client)
    finally:
        await client.close()


def make_llm(settings: Settings, limiter: RateLimiter) -> LlmClient:
    choice = load_choice(settings)
    if choice.problem:
        logger.error("%s; using %s", choice.problem, choice.primary)
    chat = NvidiaChat(settings.nvidia_base_url, settings.nvidia_api_key)
    return LlmClient(chat, limiter, choice, settings.llm_thinking)


async def warm_embedder(settings: Settings, embedder: Embedder, index: VectorSearch) -> str | None:
    """Load a local model now, so the first question does not wait. Returns a problem or None."""
    if settings.embedding_provider != "local" or not index.available:
        return None
    try:
        await embedder.embed_queries(["warm up"])
    except AppError:
        logger.error("the local embedding model could not be loaded")
        return "local embedding model is unavailable; run scripts/download_model.py"
    return None


def readiness_check(
    settings: Settings,
    store: HadithStore,
    index: VectorSearch,
    llm: LlmClient,
    startup_problem: str | None = None,
) -> Callable[[], Awaitable[dict]]:
    # The corpus is read-only while serving, so it is counted once.
    counts = store.collection_counts()
    expected = store.chunk_count(settings.enabled_collections)
    missing = [name for name in settings.enabled_collections if not counts.get(name)]

    async def check() -> dict:
        problems: list[str] = []
        if missing:
            problems.append(f"collections not ingested: {', '.join(missing)}")
        try:
            stored: int | None = await asyncio.wait_for(
                index.count(settings.enabled_collections), READINESS_TIMEOUT
            )
        except Exception as exc:  # any client error means the same thing here
            logger.warning("qdrant readiness check failed: %s", type(exc).__name__)
            stored = None
            problems.append("vector index is unavailable; keyword search only")
        if stored == 0:
            problems.append("no vectors are loaded; keyword search only")
        elif stored is not None and stored < expected:
            problems.append(f"{expected - stored} vectors are missing")
        if startup_problem:
            problems.append(startup_problem)
        if llm.choice.problem:
            problems.append(llm.choice.problem)
        problems += [f"model {model} is no longer available" for model in sorted(llm.gone)]
        return {
            "ready": not missing,
            "collections": counts,
            "vectors": {"stored": stored, "expected": expected},
            "llm": {
                "model": llm.choice.primary,
                "fallback": llm.choice.fallback,
                "by_task": llm.choice.by_task,
            },
            "problems": problems,
        }

    return check


@asynccontextmanager
async def open_services(settings: Settings) -> AsyncIterator[Services]:
    store = HadithStore(settings.hadith_db)
    limiter = RateLimiter(settings.nvidia_requests_per_minute)
    try:
        async with (
            AppDatabase.open(settings.app_db) as db,
            AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_db)) as checkpointer,
            httpx.AsyncClient() as client,
            open_vector_search(settings) as index,
        ):
            http = NvidiaHttp(client, settings.nvidia_api_key.get_secret_value(), limiter)
            llm = make_llm(settings, limiter)
            embedder = make_embedder(settings, http)
            reranker = make_reranker(settings, http)
            retriever = HybridRetriever(store, embedder, index, reranker, settings)
            warmth = KeepWarm(retriever.warm)
            graph = build_graph(GraphDeps(store, retriever, llm, settings), checkpointer)
            await asyncio.to_thread(store.warm_up)
            # A reranker that is down is found out here, not by the first question.
            problem, _ = await asyncio.gather(
                warm_embedder(settings, embedder, index), reranker.score("warm up", ["warm up"])
            )
            readiness = await asyncio.to_thread(
                readiness_check, settings, store, index, llm, problem
            )
            try:
                yield Services(
                    settings=settings,
                    db=db,
                    auth=AuthService(db, settings),
                    store=store,
                    chat=ChatService(graph, store, warmth.wake),
                    wake=warmth.wake,
                    readiness=readiness,
                    auth_limiter=SlidingWindowLimiter(settings.login_attempts_per_minute),
                    chat_limiter=SlidingWindowLimiter(settings.chat_messages_per_minute),
                )
            finally:
                warmth.stop()
    finally:
        store.close()
