"""Reranking on this computer with a small cross-encoder in ONNX format. No network and no API key."""

import asyncio
import logging
from collections.abc import Sequence
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)
MAX_TOKENS = 512


class LocalReranker:
    """Reads the question and a passage together, so it sees more than a comparison of two vectors.

    The model knows English only. It scores one passage of each hadith: every passage takes about 25 ms on a
    two-core laptop, and most of the time would go into long stories.
    """

    one_passage = True

    def __init__(self, folder: Path, threads: int) -> None:
        self._folder = folder
        self._threads = threads
        self._session = None
        self._tokenizer = None
        self._inputs: set[str] = set()
        self._lock = asyncio.Lock()

    async def score(self, query: str, passages: Sequence[str]) -> list[float] | None:
        if not passages:
            return []
        async with self._lock:  # one run already uses every allowed thread
            try:
                return await asyncio.to_thread(self._run, query, list(passages))
            except Exception as exc:  # onnxruntime has error classes of its own; an order is no reason to fail
                logger.warning("local reranker failed: %s", type(exc).__name__)
                return None

    def _load(self) -> None:
        import onnxruntime
        from tokenizers import Tokenizer

        model = next(iter(sorted(self._folder.glob("*.onnx"))), None)
        if model is None:
            raise FileNotFoundError(self._folder)
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = self._threads
        self._tokenizer = Tokenizer.from_file(str(self._folder / "tokenizer.json")).compile()
        self._session = onnxruntime.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}

    def _run(self, query: str, passages: list[str]) -> list[float]:
        if self._session is None:
            self._load()
        # One after the other: padding a batch to one length was slower on this kind of processor.
        pairs = self._tokenizer.encode_batch([(query, text) for text in passages], padding=None, truncation=None)
        scores = [self._forward(list(pair.ids), list(pair.type_ids)) for pair in pairs]
        if not np.isfinite(scores).all():
            raise ValueError("no usable scores")
        return scores

    def _forward(self, ids: list[int], types: list[int]) -> float:
        if len(ids) > MAX_TOKENS:  # the model can read no more; only the order depends on it, never a shown text
            ids, types = [*ids[: MAX_TOKENS - 1], ids[-1]], types[:MAX_TOKENS]
        values = {"input_ids": ids, "attention_mask": [1] * len(ids), "token_type_ids": types}
        feed = {name: np.array([row], dtype=np.int64) for name, row in values.items() if name in self._inputs}
        return float(self._session.run(None, feed)[0].reshape(-1)[0])
