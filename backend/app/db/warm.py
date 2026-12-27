"""Keeping the search data in memory, so that a question does not wait for a slow disk.

Windows moves memory that has not been used for a while to the page file. After a pause the first search
then took more than a minute on a laptop with a hard disk, because it reads small pieces from everywhere.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

logger = logging.getLogger(__name__)
_BLOCK = 8 * 1024 * 1024
AGAIN_AFTER = 60.0
STAY_WARM = 900.0  # after the last sign of a user, so an idle server leaves the memory to others


def read_ahead(path: Path) -> None:
    """Bring a file into the system's cache. In order this is far quicker than row by row."""
    with path.open("rb", buffering=0) as handle:
        while handle.read(_BLOCK):
            pass


class KeepWarm:
    """Uses the search data once a minute while somebody is there."""

    def __init__(self, warm: Callable[[], Awaitable[None]]) -> None:
        self._warm = warm
        self._until = 0.0
        self._task: asyncio.Task | None = None

    def wake(self) -> None:
        """Somebody is there. Starts at once and never waits."""
        self._until = time.monotonic() + STAY_WARM
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while time.monotonic() < self._until:
            started = time.monotonic()
            try:
                await self._warm()
            except Exception:  # only a help, so a question must never fail because of it
                logger.exception("could not warm up the search")
            if (seconds := time.monotonic() - started) > 2:
                logger.info("search data brought back into memory in %.1fs", seconds)
            await asyncio.sleep(AGAIN_AFTER)

    def stop(self) -> None:
        if self._task:
            self._task.cancel()
