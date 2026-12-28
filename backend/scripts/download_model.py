"""Download the local models once, at pinned revisions, and check them: embeddings and reranker."""

import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

import _bootstrap  # noqa: F401
import httpx

from app.config import get_settings


@dataclass(frozen=True)
class Model:
    repository: str
    revision: str
    files: dict[str, str]  # name in the repository and its checksum


EMBEDDING = Model(
    "intfloat/multilingual-e5-small",
    "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    {
        "onnx/model_qint8_avx512_vnni.onnx": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
        "onnx/tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    },
)
RERANKER = Model(
    "cross-encoder/ms-marco-MiniLM-L6-v2",
    "233902d25c440f23af6f7d6e94d2946bac0bee0a",
    {
        "onnx/model_quint8_avx2.onnx": "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
        "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    },
)


def main() -> int:
    settings = get_settings()
    wanted = [(EMBEDDING, "EMBEDDING_MODEL", settings.embedding_model, settings.embedding_folder)]
    if settings.reranker == "local":
        wanted.append((RERANKER, "RERANKER_MODEL", settings.reranker_model, settings.reranker_folder))
    for model, name, chosen, folder in wanted:
        if chosen != model.repository:
            print(f"This script only knows {model.repository}; {name} is {chosen}.")
            return 1
        if not download(model, folder):
            return 1
    return 0


def download(model: Model, folder: Path) -> bool:
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in model.files.items():
        target = folder / name.rsplit("/", 1)[-1]
        if target.exists() and _sha256(target) == expected:
            print(f"ok       {target.name}")
            continue
        partial = target.with_suffix(".part")
        url = f"https://huggingface.co/{model.repository}/resolve/{model.revision}/{name}"
        with (
            httpx.stream("GET", url, follow_redirects=True, timeout=60) as reply,
            partial.open("wb") as out,
        ):
            reply.raise_for_status()
            for block in reply.iter_bytes():
                out.write(block)
        if _sha256(partial) != expected:
            partial.unlink()
            print(f"FAILED   {target.name}: checksum differs; nothing was kept")
            return False
        partial.replace(target)
        print(f"saved    {target.name}")
    return True


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


if __name__ == "__main__":
    sys.exit(main())
