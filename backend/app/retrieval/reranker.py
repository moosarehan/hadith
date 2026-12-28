"""Reranking behind one interface. Any failure means: keep the RRF order."""

import asyncio
import logging
import time
from collections.abc import Callable, Sequence
from typing import Protocol

from app.errors import AppError
from app.llm.nvidia import NvidiaHttp

logger = logging.getLogger(__name__)
MAX_PASSAGES = 512
TIMEOUT = 5.0
# After a failure the reranker is left alone for a while. The pause doubles while it keeps failing. When it is
# over, a call in the background finds out whether it works again, so no question waits for that.
REST_SECONDS = 300.0
LONGEST_REST = 3600.0


class Reranker(Protocol):
    one_passage: bool  # score only the best fitting English passage of each hadith

    async def score(self, query: str, passages: Sequence[str]) -> list[float] | None:
        """One score per passage, or None when scores are unavailable."""


class NoReranker:
    one_passage = False

    async def score(self, query: str, passages: Sequence[str]) -> list[float] | None:
        return None


class NvidiaReranker:
    one_passage = False

    def __init__(
        self,
        http: NvidiaHttp,
        base_url: str,
        model: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clock = clock
        self._resting_until = float("-inf")
        self._rest = REST_SECONDS
        self._failed = False
        self._probe: asyncio.Task | None = None
        self._http = http
        self._url = f"{base_url}/{model}/reranking"
        self._model = model

    async def score(self, query: str, passages: Sequence[str]) -> list[float] | None:
        if self._clock() < self._resting_until:
            return None
        if self._failed:
            if self._probe is None or self._probe.done():
                self._probe = asyncio.create_task(self._ask("is it back?", ["yes"]))
            return None
        return await self._ask(query, passages)

    async def _ask(self, query: str, passages: Sequence[str]) -> list[float] | None:
        payload = {
            "model": self._model,
            "query": {"text": query},
            "passages": [{"text": passage} for passage in passages],
        }
        try:
            reply = await self._http.post(self._url, payload, TIMEOUT, "rerank", attempts=1)
            scores = {row["index"]: float(row["logit"]) for row in reply["rankings"]}
            ordered = [scores[index] for index in range(len(passages))]
        except (AppError, KeyError, TypeError, ValueError):
            if self._clock() < self._resting_until:
                return None  # another question already found out
            self._failed = True
            self._resting_until = self._clock() + self._rest
            logger.warning("reranker failed; keeping RRF order for %.0fs", self._rest)
            self._rest = min(self._rest * 2, LONGEST_REST)
            return None
        self._failed = False
        self._rest = REST_SECONDS
        return ordered
