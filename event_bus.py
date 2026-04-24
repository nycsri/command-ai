"""
In-process SSE event bus.
Agents call emit() after each significant step; the /stream endpoint
drains the per-request queue and forwards events to connected browsers.
"""

import asyncio
from typing import Optional


class EventBus:
    def __init__(self):
        self._subs: dict[int, list[asyncio.Queue]] = {}

    def subscribe(self, request_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subs.setdefault(request_id, []).append(q)
        return q

    def unsubscribe(self, request_id: int, q: asyncio.Queue):
        bucket = self._subs.get(request_id, [])
        if q in bucket:
            bucket.remove(q)
        if not bucket:
            self._subs.pop(request_id, None)

    async def emit(self, request_id: int, event: dict):
        for q in list(self._subs.get(request_id, [])):
            await q.put(event)


# Singleton shared between api.py and main.py
event_bus = EventBus()
