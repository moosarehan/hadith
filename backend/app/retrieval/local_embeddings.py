"""Embeddings on this computer with an E5 model in ONNX format. No network and no API key."""

import asyncio
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from app.errors import ProviderUnavailableError

MAX_TOKENS = 512
WINDOW_OVERLAP = 64
FORWARD_BATCH = 8  # measured fastest on a two-core laptop
_NEEDS_TOKEN_TYPES = "token_type_ids"


class LocalEmbedder:
    """E5 models need the words "query: " or "passage: " in front of every text."""

    def __init__(self, folder: Path, model: str, dimensions: int, threads: int) -> None:
        self._folder = folder
        self.model = model
        self.dimensions = dimensions
        self._threads = threads
        self._session = None
        self._tokenizer = None
        self._lock = asyncio.Lock()

    async def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return await self._embed([f"passage: {text}" for text in texts])

    async def embed_queries(self, texts: Sequence[str]) -> list[list[float]]:
        return await self._embed([f"query: {text}" for text in texts])

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        async with self._lock:  # one run already uses every allowed thread
            vectors = await asyncio.to_thread(self._run, texts)
        if vectors.shape != (len(texts), self.dimensions) or not np.isfinite(vectors).all():
            raise ProviderUnavailableError
        return vectors.tolist()

    def _load(self) -> None:
        import onnxruntime
        from tokenizers import Tokenizer

        models = sorted(self._folder.glob("*.onnx"))
        if not models:
            raise ProviderUnavailableError
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = self._threads
        self._tokenizer = Tokenizer.from_file(str(self._folder / "tokenizer.json")).compile()
        self._session = onnxruntime.InferenceSession(
            str(models[0]), options, providers=["CPUExecutionProvider"]
        )

    def _run(self, texts: list[str]) -> np.ndarray:
        if self._session is None:
            self._load()
        windows: list[list[int]] = []
        owners: list[int] = []
        for owner, encoding in enumerate(self._tokenizer.encode_batch(texts)):
            parts = split_tokens(list(encoding.ids))
            windows += parts
            owners += [owner] * len(parts)
        totals = np.zeros((len(texts), self.dimensions), dtype=np.float32)
        # Similar lengths together, so little time is spent on padding.
        order = sorted(range(len(windows)), key=lambda i: len(windows[i]))
        for start in range(0, len(order), FORWARD_BATCH):
            rows = order[start : start + FORWARD_BATCH]
            found = self._forward([windows[i] for i in rows])
            np.add.at(totals, [owners[i] for i in rows], found)
        return _unit(totals)

    def _forward(self, windows: list[list[int]]) -> np.ndarray:
        width = max(map(len, windows))
        ids = np.zeros((len(windows), width), dtype=np.int64)
        mask = np.zeros_like(ids)
        for row, window in enumerate(windows):
            ids[row, : len(window)] = window
            mask[row, : len(window)] = 1
        ids[mask == 0] = self._tokenizer.token_to_id("<pad>")
        inputs = {"input_ids": ids, "attention_mask": mask}
        if _NEEDS_TOKEN_TYPES in {i.name for i in self._session.get_inputs()}:
            inputs[_NEEDS_TOKEN_TYPES] = np.zeros_like(ids)
        hidden = self._session.run(None, inputs)[0]
        weights = mask[:, :, None].astype(np.float32)
        return _unit((hidden * weights).sum(axis=1) / weights.sum(axis=1))


def split_tokens(ids: list[int]) -> list[list[int]]:
    """Overlapping windows for an over-long text, so nothing is cut off silently."""
    if len(ids) <= MAX_TOKENS:
        return [ids]
    first, body, last = ids[:1], ids[1:-1], ids[-1:]  # keep the start and end markers
    size = MAX_TOKENS - 2
    starts = range(0, len(body) - WINDOW_OVERLAP, size - WINDOW_OVERLAP)
    return [first + body[start : start + size] + last for start in starts]


def _unit(rows: np.ndarray) -> np.ndarray:
    return rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-12)
