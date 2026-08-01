"""Server-Sent Events — Technical PRD §7.

One-way push is all this product needs, and SSE gives it with browser-native
reconnection. The `seq` cursor is emitted as the SSE event id, so a reconnecting
browser sends `Last-Event-ID` and resumes exactly where it left off.

Two constraints from the PRD are enforced here rather than assumed:

- A connection cap, refused with 503 + Retry-After. A stream holds a database
  session for its lifetime; exhausting the pool would take down the API for
  everyone, so this fails loudly and early.
- Heartbeats. Idle SSE connections are killed by proxies and load balancers
  without one.

`follow=0` sends the backlog and closes — a client that only wants to catch up
should not have to hold a stream open.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.auth import CurrentParticipant, SessionDep, WorkspaceDep
from app.realtime import get_bus
from app.routers.workspaces import _resolve_workshop

facilitator = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}")
participant = APIRouter(prefix="/api/v1")

# Per instance. A workshop is tens of people, not thousands; this is a guard
# against runaway clients rather than a capacity plan.
MAX_CONCURRENT_STREAMS = 200
POLL_SECONDS = 1.0
HEARTBEAT_SECONDS = 15.0

_open_streams = 0

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    # nginx and Cloud Run buffer by default, which turns a stream into a stall.
    "X-Accel-Buffering": "no",
}


def _resolve_cursor(after: int | None, last_event_id: str | None) -> int:
    """An explicit ?after wins; otherwise honour the browser's Last-Event-ID."""
    if after is not None:
        return after
    if last_event_id:
        try:
            return int(last_event_id)
        except ValueError:
            return 0
    return 0


def _frame(seq: int, kind: str, payload: dict) -> str:
    return f"id: {seq}\nevent: {kind}\ndata: {json.dumps(payload)}\n\n"


async def _stream(
    session: SessionDep, workshop_id: uuid.UUID, cursor: int, follow: bool, request: Request
) -> AsyncIterator[str]:
    global _open_streams
    _open_streams += 1
    bus = get_bus()
    since_heartbeat = 0.0
    try:
        while True:
            events = await asyncio.to_thread(bus.read_since, session, workshop_id, cursor)
            for event in events:
                cursor = event.seq
                yield _frame(event.seq, event.kind, event.payload or {})

            if not follow:
                return
            if await request.is_disconnected():
                return

            await asyncio.sleep(POLL_SECONDS)
            since_heartbeat += POLL_SECONDS
            if since_heartbeat >= HEARTBEAT_SECONDS:
                since_heartbeat = 0.0
                # A comment frame: ignored by EventSource, keeps proxies honest.
                yield ": ping\n\n"
    finally:
        _open_streams -= 1


def _too_many() -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "success": False,
            "data": None,
            "error": {
                "code": "too_many_streams",
                "message": "Too many open event streams. Retry shortly.",
            },
        },
        headers={"Retry-After": "5"},
    )


@facilitator.get("/events/stream")
async def facilitator_stream(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
    request: Request,
    after: int | None = Query(default=None, ge=0),
    follow: int = Query(default=1),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    if _open_streams >= MAX_CONCURRENT_STREAMS:
        return _too_many()
    return StreamingResponse(
        _stream(session, workshop.id, _resolve_cursor(after, last_event_id), bool(follow), request),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@participant.get("/session/events/stream")
async def participant_stream(  # type: ignore[no-untyped-def]
    participant_: CurrentParticipant,
    session: SessionDep,
    request: Request,
    after: int | None = Query(default=None, ge=0),
    follow: int = Query(default=1),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
):
    """Participants never name a workshop — it comes from their signed cookie."""
    if _open_streams >= MAX_CONCURRENT_STREAMS:
        return _too_many()
    return StreamingResponse(
        _stream(
            session,
            participant_.workshop_id,
            _resolve_cursor(after, last_event_id),
            bool(follow),
            request,
        ),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
