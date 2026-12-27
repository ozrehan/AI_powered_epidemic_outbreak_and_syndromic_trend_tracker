"""Stage 3 — Server-Sent Events (SSE) event bus.

A small in-process event bus + ``GET /events`` endpoint. The
coordinator wires it in main.py like this::

    from sse import bus, make_events_router
    app.include_router(make_events_router(bus))

    # from the clinic / IDSP code, with the bus injected:
    bus.publish("clinic.report", {"facility_id": 3, "disease": "Dengue", "cases": 12})

Events published so far:
    clinic.report   a clinic report was submitted (build/backend/clinic.py)
    idsp.import     a weekly IDSP PDF was imported (scripts/fetch_idsp.py)
    idsp.check      a daily IDSP check ran (ok / failed)

The bus is in-process only: every subscriber is connected to the
same running server. That is enough for the dashboard's live feed;
a multi-server deployment would need Redis pub/sub instead (not
built here — say so if asked).

Heartbeat: a ``: heartbeat`` comment line is sent every
HEARTBEAT_SECONDS so proxies and the browser do not drop the
connection. A client that sees no line for 2 x HEARTBEAT_SECONDS
should reconnect.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

HEARTBEAT_SECONDS = 15


class EventBus:
    """In-process pub/sub. ``publish`` is safe to call from sync code
    (clinic submit handlers) and from other threads: it appends to
    each subscriber queue via the running loop when there is one,
    and always keeps the event in the recent-events buffer."""

    def __init__(self, max_buffer: int = 100):
        self._subscribers: set[asyncio.Queue] = set()
        self._buffer: list[dict] = []
        self._max_buffer = max_buffer
        self._loop: asyncio.AbstractEventLoop | None = None

    def publish(self, event_type: str, payload: dict) -> dict:
        event = {"type": event_type, "payload": payload,
                 "ts": time.time()}
        self._buffer.append(event)
        del self._buffer[: -self._max_buffer]
        loop = self._loop
        if loop is not None and loop.is_running():
            for q in list(self._subscribers):
                loop.call_soon_threadsafe(q.put_nowait, event)
        else:
            # No loop running (e.g. called from a plain test): deliver
            # synchronously to any queue that already exists.
            for q in list(self._subscribers):
                q.put_nowait(event)
        return event

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    def recent(self, limit: int = 20) -> list[dict]:
        return list(self._buffer[-limit:])


# Module-level bus: the one instance the whole backend shares.
bus = EventBus()


def format_sse(event: dict) -> str:
    return (f"event: {event['type']}\n"
            f"data: {json.dumps(event['payload'])}\n\n")


async def event_stream(bus_: EventBus) -> AsyncIterator[str]:
    """Yield SSE lines: one buffered replay is NOT sent (a new
    subscriber gets only new events); a heartbeat comment is sent
    every HEARTBEAT_SECONDS."""
    q = bus_.subscribe()
    bus_._loop = asyncio.get_running_loop()
    try:
        while True:
            try:
                event = await asyncio.wait_for(q.get(),
                                               timeout=HEARTBEAT_SECONDS)
                yield format_sse(event)
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
    finally:
        bus_.unsubscribe(q)


def make_events_router(bus_: EventBus | None = None) -> APIRouter:
    """Router for ``GET /events``. NOT wired into main.py — the
    coordinator wires it (see module docstring)."""
    bus_ = bus_ or bus
    router = APIRouter()

    @router.get("/events")
    async def events():
        return StreamingResponse(
            event_stream(bus_),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache",
                     "X-Accel-Buffering": "no"},
        )

    @router.get("/events/recent")
    async def recent(limit: int = 20):
        """Debug/read endpoint: the last events, for a dashboard that
        just loaded and missed the live stream."""
        return {"events": bus_.recent(limit)}

    return router
