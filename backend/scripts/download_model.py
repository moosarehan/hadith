"""Download the local embedding model once, at a pinned revision, and check it."""

import hashlib
import sys
from pathlib import Path

import _bootstrap  # noqa: F401
import httpx

from app.config import get_settings

REPOSITORY = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
FILES = {
    "onnx/model_qint8_avx512_vnni.onnx": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
    "onnx/tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}


def main() -> int:
    settings = get_settings()
    if settings.embedding_model != REPOSITORY:
        print(f"This script only knows {REPOSITORY}; EMBEDDING_MODEL is {settings.embedding_model}.")
        return 1
    folder = settings.embedding_folder
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        target = folder / name.rsplit("/", 1)[-1]
        if target.exists() and _sha256(target) == expected:
            print(f"ok       {target.name}")
            continue
        partial = target.with_suffix(".part")
        url = f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{name}"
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
            return 1
        partial.replace(target)
        print(f"saved    {target.name}")
    return 0


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


if __name__ == "__main__":
    sys.exit(main())
