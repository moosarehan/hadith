"""Shared NVIDIA transport: one rate limiter, bounded retries, typed failures."""

import asyncio
import logging
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx

from app.errors import ProviderQuotaError, ProviderUnavailableError

logger = logging.getLogger(__name__)
T = TypeVar("T")
MAX_ATTEMPTS = 3
MAX_WAIT_SECONDS = 30.0
LONGEST_PAUSE = 16.0


class ProviderFailure(Exception):
    """One failed HTTP attempt. status is None for timeouts and connection errors."""

    def __init__(
        self, status: int | None, retry_after: float | None = None, timed_out: bool = False
    ) -> None:
        super().__init__(f"provider status {status}")
        self.status = status
        self.timed_out = timed_out
        self.retry_after = retry_after


class ModelGoneError(ProviderUnavailableError):
    """The model was retired (410) or is not offered to this account (404)."""


class RequestRejectedError(ProviderUnavailableError):
    """A 4xx that retrying cannot fix, such as an unsupported parameter."""


class RateLimiter:
    """At most `per_minute` calls in any 60 seconds, shared by every NVIDIA call.

    NVIDIA has a limit of its own for each model, so one that refuses us is paused by itself.
    """

    def __init__(
        self,
        per_minute: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._limit = per_minute
        self._clock = clock
        self.sleep = sleep
        self._calls: deque[float] = deque()
        self._paused_until: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def acquire(self, name: str = "") -> None:
        """Wait until `name` is no longer paused and one more call fits into the minute."""
        while (wait := self._paused_until.get(name, 0.0) - self._clock()) > 0:
            await self.sleep(wait)
        async with self._lock:
            while (wait := self._wait_time()) > 0:
                await self.sleep(wait)
            self._calls.append(self._clock())

    def pause(self, name: str, seconds: float) -> None:
        self._paused_until[name] = max(self._paused_until.get(name, 0.0), self._clock() + seconds)

    def _wait_time(self) -> float:
        now = self._clock()
        while self._calls and now - self._calls[0] >= 60:
            self._calls.popleft()
        return 60 - (now - self._calls[0]) if len(self._calls) >= self._limit else 0.0


async def with_retries(
    limiter: RateLimiter,
    call: Callable[[], Awaitable[T]],
    name: str,
    task: str = "",
    attempts: int = MAX_ATTEMPTS,
    retry_timeouts: bool = False,
    patience: float | None = None,
) -> T:
    """Retry 5xx and network failures up to `attempts` times, then raise a typed API error.

    When NVIDIA is busy it takes fewer calls a minute and counts the refused ones too. On 2026-12-27
    it took 11 a minute from us, but only 1 to 4 while every refusal was repeated within two seconds.
    So a 429 stops the calls to this model for a while that doubles each time, until `patience`
    (MAX_WAIT_SECONDS) is used up. With one attempt only, nobody waits.
    """
    if patience is None:
        patience = MAX_WAIT_SECONDS
    failed = 0
    refused = 0
    waited = 0.0
    while True:
        await limiter.acquire(name)
        try:
            return await call()
        except ProviderFailure as failure:
            logger.warning("%s %s failed with status %s", name, task, failure.status)
            if failure.status in {404, 410}:
                raise ModelGoneError from failure
            if failure.status == 429:
                refused += 1
                wait = failure.retry_after or min(2.0**refused, LONGEST_PAUSE) * random.uniform(0.75, 1)
                waited += wait
                if attempts == 1 or waited > patience:
                    raise ProviderQuotaError from failure
                limiter.pause(name, wait)
                continue
            if failure.status is not None and failure.status < 500:
                raise RequestRejectedError from failure
            failed += 1
            # Repeating the timeout of a slow call would only double the user's wait.
            if failed == attempts or (failure.timed_out and not retry_timeouts):
                raise ProviderUnavailableError from failure
            wait = failure.retry_after or 2.0**failed + random.uniform(0, 1)
            await limiter.sleep(min(wait, MAX_WAIT_SECONDS))


def retry_after_seconds(headers: httpx.Headers) -> float | None:
    try:
        return max(0.0, float(headers["retry-after"]))
    except (KeyError, ValueError):
        return None


class NvidiaHttp:
    """Plain JSON POST for embeddings and reranking."""

    def __init__(self, client: httpx.AsyncClient, api_key: str, limiter: RateLimiter) -> None:
        self._client = client
        self._headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
        self._limiter = limiter

    async def post(
        self, url: str, payload: dict, timeout: float, label: str, attempts: int = MAX_ATTEMPTS
    ) -> dict:
        async def once() -> dict:
            try:
                response = await self._client.post(
                    url, json=payload, headers=self._headers, timeout=timeout
                )
            except httpx.TransportError as exc:
                raise ProviderFailure(None) from exc
            if response.status_code != 200:
                raise ProviderFailure(response.status_code, retry_after_seconds(response.headers))
            return response.json()

        return await with_retries(self._limiter, once, label, attempts=attempts)
