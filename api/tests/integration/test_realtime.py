"""Realtime event stream — Technical PRD §7.

Events are rows in `events`; the transport only carries an id. That keeps us
under Postgres NOTIFY's 8000-byte payload cap and means a client that missed
an event can always reconstruct state by reading the table.

Two bus implementations share these tests: polling (works anywhere, including
SQLite) and LISTEN/NOTIFY (Postgres). The behaviour must be identical.
"""

import pytest
from fastapi.testclient import TestClient

from app.models import Event
from app.realtime import PollingBus


@pytest.fixture(name="live_workshop")
def live_workshop_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    headers = {"X-Dev-User": user.email}
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers=headers,
    ).json()["data"]
    client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}/live", headers=headers
    )
    return workshop, workspace, headers


def test_publishing_an_event_writes_a_row(session, live_workshop) -> None:
    workshop, workspace, _ = live_workshop
    bus = PollingBus()

    event = bus.publish(
        session,
        workspace_id=workspace.id,
        workshop_id=workshop["id"],
        kind="pain_point.created",
        payload={"count": 1},
    )

    stored = session.get(Event, event.seq)
    assert stored is not None
    assert stored.kind == "pain_point.created"
    assert stored.payload == {"count": 1}


def test_reading_events_after_a_cursor(session, live_workshop) -> None:
    workshop, workspace, _ = live_workshop
    bus = PollingBus()
    kwargs = {"workspace_id": workspace.id, "workshop_id": workshop["id"]}

    first = bus.publish(session, kind="a", payload={}, **kwargs)
    second = bus.publish(session, kind="b", payload={}, **kwargs)

    after_first = bus.read_since(session, workshop["id"], after_id=first.seq)

    assert [e.kind for e in after_first] == ["b"]
    assert after_first[0].seq == second.seq


def test_events_are_scoped_to_one_workshop(session, client, live_workshop, make_workspace) -> None:
    workshop, workspace, headers = live_workshop
    other = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Another"},
        headers=headers,
    ).json()["data"]
    bus = PollingBus()

    bus.publish(
        session,
        workspace_id=workspace.id,
        workshop_id=workshop["id"],
        kind="mine",
        payload={},
    )
    bus.publish(
        session, workspace_id=workspace.id, workshop_id=other["id"], kind="theirs", payload={}
    )

    assert [e.kind for e in bus.read_since(session, workshop["id"], after_id=0)] == ["mine"]


def test_submitting_a_pain_point_publishes_an_event(client, session, live_workshop) -> None:
    workshop, _, _ = live_workshop
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "d@a.com"},
    )

    client.post(
        "/api/v1/pain-points",
        json={"text": "Slow month-end close", "category": "manual_process"},
    )

    events = PollingBus().read_since(session, workshop["id"], after_id=0)
    assert [e.kind for e in events] == ["pain_point.created"]


def test_facilitator_can_poll_the_event_feed(client, live_workshop) -> None:
    """A cursor-based JSON feed backs the SSE stream and is what tests assert on."""
    workshop, workspace, headers = live_workshop
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "d@a.com"},
    )
    client.post("/api/v1/pain-points", json={"text": "x", "category": "pain_point"})

    response = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}/events?after=0",
        headers=headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["events"][0]["kind"] == "pain_point.created"
    assert data["cursor"] >= 1


def test_event_feed_is_tenant_scoped(client, live_workshop, make_workspace) -> None:
    workshop, workspace, _ = live_workshop
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}/events?after=0",
        headers={"X-Dev-User": intruder.email},
    )

    assert response.status_code == 404
