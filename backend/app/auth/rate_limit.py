"""In-memory sliding window. Covers one process only; use a shared store to scale out."""

import math
import time
from collections import deque
from collections.abc import Callable

from app.errors import AppError

WINDOW_SECONDS = 60.0
MAX_KEYS = 10_000


class SlidingWindowLimiter:
    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}

    def check(self, key: str) -> None:
        """Record one hit, or raise 429 when the window is full."""
        now = self._clock()
        if len(self._hits) >= MAX_KEYS:
            self._drop_idle(now)
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= self._limit:
            wait = max(1, math.ceil(WINDOW_SECONDS - (now - hits[0])))
            raise AppError(
                429, "rate_limited", "Too many requests. Try again shortly.", {"Retry-After": str(wait)}
            )
        hits.append(now)

    def _drop_idle(self, now: float) -> None:
        self._hits = {
            key: hits for key, hits in self._hits.items() if hits and now - hits[-1] < WINDOW_SECONDS
        }
