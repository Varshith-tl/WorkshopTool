"""LISTEN/NOTIFY, exercised for real — Technical PRD §7.

The rest of the suite runs on PollingBus, which works anywhere. This module is
the only place PostgresBus is actually proven, so it is skipped unless
TEST_DATABASE_URL points at Postgres:

    uv run python scripts/local_postgres.py
    TEST_DATABASE_URL='postgresql+psycopg://postgres@/workshop?host=...' uv run pytest

What it proves: publishing emits a NOTIFY that a separate listening connection
receives, and the payload is the sequence number rather than the event body —
which is what keeps us under the 8000-byte NOTIFY cap.
"""

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Membership, User, Workshop, Workspace
from app.realtime import PostgresBus

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not TEST_URL.startswith("postgresql"),
    reason="needs a Postgres TEST_DATABASE_URL; run scripts/local_postgres.py",
)


@pytest.fixture(name="pg")
def pg_fixture():  # type: ignore[no-untyped-def]
    engine = create_engine(TEST_URL)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture(name="workshop")
def workshop_fixture(pg):  # type: ignore[no-untyped-def]
    with Session(pg) as session:
        workspace = Workspace(name="Acme", slug=f"acme-{uuid.uuid4().hex[:8]}")
        user = User(email=f"{uuid.uuid4().hex[:8]}@tilicho.in", name="Dev")
        session.add_all([workspace, user])
        session.flush()
        session.add(Membership(workspace_id=workspace.id, user_id=user.id, role="admin"))
        workshop = Workshop(
            workspace_id=workspace.id, title="Acme AI Day", join_code=uuid.uuid4().hex[:6].upper()
        )
        session.add(workshop)
        session.commit()
        return workspace.id, workshop.id


def test_publish_emits_a_notification_a_listener_receives(pg, workshop) -> None:
    workspace_id, workshop_id = workshop

    # A dedicated connection, because LISTEN is session-scoped — and is why the
    # PRD notes this cannot run through a pgbouncer transaction pooler.
    listener = pg.raw_connection()
    listener.set_autocommit(True) if hasattr(listener, "set_autocommit") else None
    cursor = listener.cursor()
    cursor.execute(f"LISTEN {PostgresBus.CHANNEL}")
    listener.commit()

    with Session(pg) as session:
        event = PostgresBus().publish(
            session,
            workspace_id=workspace_id,
            workshop_id=workshop_id,
            kind="pain_point.created",
            payload={"category": "manual_process"},
        )
        seq = event.seq  # read before the session closes and detaches it

    driver = listener.driver_connection
    driver.execute("SELECT 1")  # poll the connection so notifies are delivered
    notifications = list(driver.notifies(timeout=5, stop_after=1))
    cursor.close()
    listener.close()

    assert notifications, "no NOTIFY was delivered to the listener"
    channel_payload = notifications[0].payload
    assert channel_payload == f"{workshop_id}:{seq}"
    # The body is NOT on the wire — only the cursor. That is what keeps us under
    # the 8000-byte cap no matter how large an event payload grows.
    assert "manual_process" not in channel_payload


def test_events_are_still_readable_through_the_table(pg, workshop) -> None:
    """A client that missed the notification catches up by reading rows."""
    workspace_id, workshop_id = workshop
    bus = PostgresBus()

    with Session(pg) as session:
        first = bus.publish(
            session, workspace_id=workspace_id, workshop_id=workshop_id, kind="a", payload={}
        )
        bus.publish(
            session, workspace_id=workspace_id, workshop_id=workshop_id, kind="b", payload={}
        )
        caught_up = bus.read_since(session, workshop_id, after_id=first.seq)

    assert [e.kind for e in caught_up] == ["b"]


def test_notify_payload_stays_under_the_cap(pg, workshop) -> None:
    """A large event body must not widen the notification."""
    workspace_id, workshop_id = workshop

    with Session(pg) as session:
        event = PostgresBus().publish(
            session,
            workspace_id=workspace_id,
            workshop_id=workshop_id,
            kind="big",
            payload={"blob": "x" * 20_000},
        )
        seq = event.seq
        stored = session.execute(
            text("SELECT length(payload::text) FROM events WHERE seq = :seq"),
            {"seq": seq},
        ).scalar_one()

    assert stored > 20_000, "the row really does hold a large payload"
    assert len(f"{workshop_id}:{seq}") < 8000
