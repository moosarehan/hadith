"""One real call to each configured model, all at once, plus the output methods of each LLM."""

import asyncio
import sys
import time
from collections.abc import Awaitable

import _bootstrap  # noqa: F401
import httpx

from app.config import Settings, get_settings
from app.errors import AppError
from app.llm.nvidia import NvidiaHttp, ProviderFailure, RateLimiter
from app.llm.provider import METHODS, LlmClient, NvidiaChat
from app.llm.schemas import RouteDecision
from app.llm.selection import ModelChoice
from app.runtime import make_embedder, make_reranker

DEADLINE = 50.0


async def timed(name: str, call: Awaitable[str]) -> bool:
    started = time.monotonic()
    try:
        result, ok = await asyncio.wait_for(call, DEADLINE), True
    except TimeoutError:
        result, ok = f"no reply within {DEADLINE:.0f}s", False
    except AppError as exc:
        cause = exc.__cause__
        status = cause.status if isinstance(cause, ProviderFailure) else None
        result, ok = f"{type(exc).__name__} (HTTP status {status})", False
    print(f"{'OK  ' if ok else 'FAIL'} {name:<52} {time.monotonic() - started:5.1f}s  {result}")
    return ok


async def check_embedding(settings: Settings, http: NvidiaHttp) -> str:
    vectors = await make_embedder(settings, http).embed_queries(["patience", "صبر"])
    return f"{len(vectors)} vectors of {len(vectors[0])} dimensions"


async def check_rerank(settings: Settings, http: NvidiaHttp) -> str:
    if settings.reranker != "nvidia":
        scores = await make_reranker(settings, http).score("patience", ["The price of wheat", "Be patient in hardship"])
        return f"not on NVIDIA; scores {scores} (the second is higher, or None without a reranker)"
    reply = await http.post(
        f"{settings.nvidia_rerank_base_url}/{settings.reranker_model}/reranking",
        {
            "model": settings.reranker_model,
            "query": {"text": "patience"},
            "passages": [{"text": "The price of wheat"}, {"text": "Be patient in hardship"}],
        },
        30, "rerank", attempts=1,
    )
    return f"best passage index {max(reply['rankings'], key=lambda r: r['logit'])['index']} (expected 1)"


async def check_llm(settings: Settings, limiter: RateLimiter, model: str, method: str) -> str:
    chat = NvidiaChat(settings.nvidia_base_url, settings.nvidia_api_key)
    client = LlmClient(chat, limiter, ModelChoice(model, ""))
    done = await client.complete_with(method, model, "route", {"question": "Sabr par hadith"}, RouteDecision)
    return f"route={done.value.route} first_try={done.first_try}"


async def main() -> int:
    settings = get_settings()
    limiter = RateLimiter(settings.nvidia_requests_per_minute)
    async with httpx.AsyncClient() as client:
        http = NvidiaHttp(client, settings.nvidia_api_key.get_secret_value(), limiter)
        checks = [
            timed(settings.embedding_model, check_embedding(settings, http)),
            timed(settings.reranker_model, check_rerank(settings, http)),
        ]
        for model in [*settings.llm_candidates, settings.llm_reserve_model]:
            checks += [
                timed(f"{model} [{method}]", check_llm(settings, limiter, model, method))
                for method in METHODS
            ]
        results = await asyncio.gather(*checks)
    print(f"{sum(results)}/{len(results)} checks passed")
    return 0 if all(results[:2]) and any(results[2:]) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
