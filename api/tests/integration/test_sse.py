"""Server-Sent Events — Technical PRD §7.

Every realtime case here is server-to-client push, so SSE is the right transport:
one-way, and browsers reconnect on their own. The stream carries the `seq` cursor
as the SSE event id, so a reconnecting browser sends `Last-Event-ID` and resumes
exactly where it stopped — no gap, no replay of what it already saw.

`follow=0` emits the backlog and closes. That is what these tests assert on, and
it is genuinely useful: a client that just wants to catch up should not have to
hold a stream open.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(name="ctx")
def ctx_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    headers = {"X-Dev-User": user.email}
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers=headers,
    ).json()["data"]
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"
    client.post(f"{base}/live", headers=headers)
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


def _contribute(client: TestClient, text: str = "Slow month-end close") -> None:
    client.post("/api/v1/pain-points", json={"text": text, "category": "manual_process"})


def _parse(body: str) -> list[dict[str, str]]:
    """Minimal SSE frame parser — id/event/data per blank-line-delimited block."""
    frames = []
    for block in body.split("\n\n"):
        if not block.strip() or block.startswith(":"):
            continue
        frame: dict[str, str] = {}
        for line in block.splitlines():
            if line.startswith(":"):
                continue
            field, _, value = line.partition(":")
            frame[field.strip()] = value.strip()
        if frame:
            frames.append(frame)
    return frames


def test_the_stream_is_an_event_stream(client: TestClient, ctx) -> None:
    response = client.get(f"{ctx['base']}/events/stream?follow=0", headers=ctx["headers"])

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    # Proxies that buffer would defeat the whole point.
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"


def test_the_backlog_is_delivered_with_cursors(client: TestClient, ctx) -> None:
    _contribute(client)
    _contribute(client, "Depot handover takes three calls")

    response = client.get(f"{ctx['base']}/events/stream?follow=0", headers=ctx["headers"])
    frames = _parse(response.text)

    kinds = [f["event"] for f in frames]
    assert kinds == ["pain_point.created", "pain_point.created"]
    # The SSE id IS the cursor, which is what makes Last-Event-ID resume work.
    assert [int(f["id"]) for f in frames] == sorted(int(f["id"]) for f in frames)


def test_last_event_id_resumes_without_replaying(client: TestClient, ctx) -> None:
    _contribute(client, "first")
    first = _parse(
        client.get(f"{ctx['base']}/events/stream?follow=0", headers=ctx["headers"]).text
    )
    cursor = first[-1]["id"]
    _contribute(client, "second")

    resumed = client.get(
        f"{ctx['base']}/events/stream?follow=0",
        headers={**ctx["headers"], "Last-Event-ID": cursor},
    )

    frames = _parse(resumed.text)
    assert len(frames) == 1, "resuming must not replay what the client already saw"


def test_an_explicit_after_cursor_also_works(client: TestClient, ctx) -> None:
    _contribute(client, "first")
    frames = _parse(
        client.get(f"{ctx['base']}/events/stream?follow=0", headers=ctx["headers"]).text
    )
    cursor = frames[-1]["id"]

    response = client.get(
        f"{ctx['base']}/events/stream?follow=0&after={cursor}", headers=ctx["headers"]
    )

    assert _parse(response.text) == []


def test_the_stream_is_tenant_scoped(client: TestClient, ctx, make_workspace) -> None:
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(
        f"{ctx['base']}/events/stream?follow=0", headers={"X-Dev-User": intruder.email}
    )

    assert response.status_code == 404


def test_participants_get_their_own_workshop_stream(client: TestClient, ctx) -> None:
    _contribute(client)

    response = client.get("/api/v1/session/events/stream?follow=0")

    assert response.status_code == 200
    assert [f["event"] for f in _parse(response.text)] == ["pain_point.created"]


def test_a_participant_stream_needs_a_session(client: TestClient) -> None:
    assert client.get("/api/v1/session/events/stream?follow=0").status_code == 401


def test_events_from_another_workshop_never_appear(client: TestClient, ctx) -> None:
    workspace, headers = ctx["workspace"], ctx["headers"]
    other = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Another"},
        headers=headers,
    ).json()["data"]
    _contribute(client, "belongs to the first workshop")

    response = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{other['id']}/events/stream?follow=0",
        headers=headers,
    )

    assert _parse(response.text) == []


def test_too_many_streams_is_refused_rather_than_exhausting_the_pool(
    client: TestClient, ctx, monkeypatch
) -> None:
    """PRD §7: a connection cap, refused with Retry-After, not a silent stall."""
    from app.routers import streams

    monkeypatch.setattr(streams, "MAX_CONCURRENT_STREAMS", 0)

    response = client.get(f"{ctx['base']}/events/stream?follow=0", headers=ctx["headers"])

    assert response.status_code == 503
    assert "retry-after" in {k.lower() for k in response.headers}


def test_the_dev_identity_can_travel_as_a_query_param(client: TestClient, ctx) -> None:
    """EventSource cannot set headers; without this the facilitator stream is unusable."""
    email = ctx["headers"]["X-Dev-User"]

    response = client.get(f"{ctx['base']}/events/stream?follow=0&dev_user={email}")

    assert response.status_code == 200


def test_a_query_param_identity_is_still_tenant_scoped(
    client: TestClient, ctx, make_workspace
) -> None:
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(
        f"{ctx['base']}/events/stream?follow=0&dev_user={intruder.email}"
    )

    assert response.status_code == 404
