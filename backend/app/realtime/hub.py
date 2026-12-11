import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import WebSocket


class RealtimeHub:
    """In-process pub/sub hub scoping events to authorized user and helpdesk channels."""

    def __init__(self) -> None:
        self._ws_connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._sse_queues: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    async def subscribe_ws(self, channels: list[str], websocket: WebSocket) -> None:
        for ch in channels:
            self._ws_connections[ch].add(websocket)

    def unsubscribe_ws(self, channels: list[str], websocket: WebSocket) -> None:
        for ch in channels:
            self._ws_connections[ch].discard(websocket)

    def subscribe_sse(self, channels: list[str]) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        for ch in channels:
            self._sse_queues[ch].add(q)
        return q

    def unsubscribe_sse(self, channels: list[str], q: asyncio.Queue[dict[str, Any]]) -> None:
        for ch in channels:
            self._sse_queues[ch].discard(q)

    async def publish(
        self,
        *,
        event_type: str,
        payload: dict[str, Any],
        user_ids: list[uuid.UUID] | None = None,
        helpdesk_ids: list[uuid.UUID] | None = None,
        include_global_staff: bool = True,
    ) -> None:
        message = {
            "event_type": event_type,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        channels: set[str] = set()
        if include_global_staff:
            channels.add("staff:global")
        for uid in user_ids or []:
            channels.add(f"user:{uid}")
        for hid in helpdesk_ids or []:
            channels.add(f"desk:{hid}")

        delivered_ws: set[WebSocket] = set()
        delivered_q: set[asyncio.Queue[dict[str, Any]]] = set()

        for ch in channels:
            for ws in list(self._ws_connections.get(ch, ())):
                if ws in delivered_ws:
                    continue
                delivered_ws.add(ws)
                try:
                    await ws.send_json(message)
                except Exception:
                    self._ws_connections[ch].discard(ws)

            for q in list(self._sse_queues.get(ch, ())):
                if q in delivered_q:
                    continue
                delivered_q.add(q)
                if not q.full():
                    q.put_nowait(message)

    def publish_sync(
        self,
        *,
        event_type: str,
        payload: dict[str, Any],
        user_ids: list[uuid.UUID] | None = None,
        helpdesk_ids: list[uuid.UUID] | None = None,
        include_global_staff: bool = True,
    ) -> None:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(
                self.publish(
                    event_type=event_type,
                    payload=payload,
                    user_ids=user_ids,
                    helpdesk_ids=helpdesk_ids,
                    include_global_staff=include_global_staff,
                )
            )
        except RuntimeError:
            # Sync unit-test context without running loop
            pass


realtime_hub = RealtimeHub()
