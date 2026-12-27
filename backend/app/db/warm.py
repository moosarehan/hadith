"""Reading a file from start to end, so that the first use does not wait for a slow disk."""

from pathlib import Path

_BLOCK = 8 * 1024 * 1024


def read_ahead(path: Path) -> None:
    """Bring a file into the system's cache. In order this is far quicker than row by row."""
    with path.open("rb", buffering=0) as handle:
        while handle.read(_BLOCK):
            pass
