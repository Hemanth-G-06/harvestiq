from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncGenerator, Dict, Set


class EventBus:
    """Lightweight in-process SSE broadcast hub per uid."""

    def __init__(self) -> None:
        self._queues: Dict[str, Set[asyncio.Queue[str]]] = {}

    def subscribe(self, uid: str) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._queues.setdefault(uid, set()).add(q)
        return q

    def unsubscribe(self, uid: str, q: asyncio.Queue[str]) -> None:
        if uid in self._queues:
            self._queues[uid].discard(q)

    async def publish(self, uid: str, event_type: str, payload: Dict[str, Any]) -> None:
        msg = json.dumps({"type": event_type, "data": payload}, ensure_ascii=False)
        for q in list(self._queues.get(uid, set())):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass

    async def stream(self, uid: str) -> AsyncGenerator[str, None]:
        q = self.subscribe(uid)
        try:
            yield f"event: connected\ndata: {json.dumps({'uid': uid})}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: update\ndata: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            self.unsubscribe(uid, q)


event_bus = EventBus()
