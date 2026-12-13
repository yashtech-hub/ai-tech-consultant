"""Daily incremental ingestion scheduler and rollback support."""

from __future__ import annotations

import asyncio
from typing import Any
from ingestion.crawler import PoliteCrawler


class DailySyncScheduler:
    """Runs periodic incremental sitemap syncs (default every 24 hours) when active."""

    def __init__(self, crawler: PoliteCrawler, interval_seconds: int = 86400) -> None:
        self.crawler = crawler
        self.interval_seconds = interval_seconds
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def start(self, source: str = "fixtures") -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop(source))

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self, source: str) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
            except asyncio.TimeoutError:
                await self.run_once(source=source)

    async def run_once(self, source: str = "fixtures", mode: str = "incremental") -> dict[str, Any]:
        return await self.crawler.run_ingestion(mode=mode, source=source)
