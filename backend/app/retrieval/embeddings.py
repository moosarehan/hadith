"""Embeddings. Passages and queries use different input types; mixing them ruins accuracy."""

import math
from collections.abc import Sequence
from typing import Literal, Protocol

from app.errors import ProviderUnavailableError
from app.llm.nvidia import NvidiaHttp

INDEX_TIMEOUT = 60.0
QUERY_TIMEOUT = 15.0


class Embedder(Protocol):
    model: str
    dimensions: int

    async def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_queries(self, texts: Sequence[str]) -> list[list[float]]: ...


class NvidiaEmbedder:
    def __init__(self, http: NvidiaHttp, base_url: str, model: str, dimensions: int) -> None:
        self._http = http
        self._url = f"{base_url}/embeddings"
        self.model = model
        self.dimensions = dimensions

    async def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return await self._embed(texts, "passage", INDEX_TIMEOUT, attempts=3)

    async def embed_queries(self, texts: Sequence[str]) -> list[list[float]]:
        # Two attempts only: a waiting user is better served by keyword search.
        return await self._embed(texts, "query", QUERY_TIMEOUT, attempts=2)

    async def _embed(
        self,
        texts: Sequence[str],
        input_type: Literal["passage", "query"],
        timeout: float,
        attempts: int,
    ) -> list[list[float]]:
        payload = {
            "model": self.model,
            "input": list(texts),
            "input_type": input_type,
            "dimensions": self.dimensions,
            "truncate": "NONE",
            "encoding_format": "float",
        }
        reply = await self._http.post(self._url, payload, timeout, "embeddings", attempts)
        rows = sorted(reply.get("data", []), key=lambda row: row["index"])
        vectors = [row["embedding"] for row in rows]
        if len(vectors) != len(texts) or not all(map(self._is_valid, vectors)):
            raise ProviderUnavailableError
        return vectors

    def _is_valid(self, vector: list[float]) -> bool:
        return len(vector) == self.dimensions and all(map(math.isfinite, vector))
