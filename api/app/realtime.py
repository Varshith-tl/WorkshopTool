"""Realtime bus — Technical PRD §7.

Server-to-client push only; every case in this product is one-way. Events are
rows in `events` and the transport carries just the `seq` cursor, so the 8000-byte
Postgres NOTIFY cap never binds and a client that missed events can always catch
up by reading the table.

Two implementations, identical behaviour:

- `PollingBus` — works on any database, including SQLite. What dev and the test
  suite use.
- `PostgresBus` — adds LISTEN/NOTIFY so a waiting subscriber wakes immediately
  instead of on the next poll tick. Requires a direct connection: LISTEN is
  incompatible with pgbouncer transaction pooling.

Both are chosen by `get_bus()`, which reads the configured database URL.
"""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Event


class RealtimeBus(Protocol):
    def publish(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        workshop_id: uuid.UUID | str,
        kind: str,
        payload: dict[str, Any],
    ) -> Event: ...

    def read_since(
        self, session: Session, workshop_id: uuid.UUID | str, after_id: int
    ) -> list[Event]: ...


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


class PollingBus:
    """Cursor-based catch-up. No database-specific features."""

    def publish(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        workshop_id: uuid.UUID | str,
        kind: str,
        payload: dict[str, Any],
    ) -> Event:
        event = Event(
            workspace_id=_as_uuid(workspace_id),
            workshop_id=_as_uuid(workshop_id),
            kind=kind,
            payload=payload,
        )
        session.add(event)
        session.commit()
        session.refresh(event)
        return event

    def read_since(
        self, session: Session, workshop_id: uuid.UUID | str, after_id: int
    ) -> list[Event]:
        return list(
            session.scalars(
                select(Event)
                .where(Event.workshop_id == _as_uuid(workshop_id), Event.seq > after_id)
                .order_by(Event.seq)
                .limit(200)
            ).all()
        )


class PostgresBus(PollingBus):
    """PollingBus plus a NOTIFY so waiting subscribers wake without a poll tick.

    The payload is deliberately just the sequence number — subscribers read the
    row. Anything larger risks the 8000-byte cap and would silently truncate.
    """

    CHANNEL = "workshop_events"

    def publish(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        workshop_id: uuid.UUID | str,
        kind: str,
        payload: dict[str, Any],
    ) -> Event:
        event = super().publish(
            session,
            workspace_id=workspace_id,
            workshop_id=workshop_id,
            kind=kind,
            payload=payload,
        )

        # Follow the connection we were handed, not global config: the session
        # may be bound to a different engine than settings.database_url names
        # (tests do exactly that). Without this the NOTIFY explodes on SQLite.
        bind = session.get_bind()
        if bind.dialect.name != "postgresql":
            return event

        from sqlalchemy import text

        # pg_notify(), not NOTIFY: the latter is a utility command and cannot
        # take bind parameters, so interpolating the payload would be the only
        # alternative — and that is an injection waiting to happen.
        session.execute(
            text("SELECT pg_notify(:channel, :msg)"),
            {"channel": self.CHANNEL, "msg": f"{event.workshop_id}:{event.seq}"},
        )
        session.commit()
        return event


_bus: RealtimeBus | None = None


def get_bus() -> RealtimeBus:
    global _bus
    if _bus is None:
        url = get_settings().database_url
        _bus = PostgresBus() if url.startswith("postgresql") else PollingBus()
    return _bus
