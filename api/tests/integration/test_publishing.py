"""What the room actually sees.

A workshop could be Launched, open, and telling the organizer "attendees can
join" while every attendee who joined got "the facilitator has not published
anything yet" — because generating an experience created a version and nobody
had enabled it.

The first version is now enabled when it is created: with one version there is
nothing to choose between, and an organizer who generated an experience plainly
wants it shown. Later versions are NOT auto-enabled, because an edit made
during a live session must not silently swap the document out from under the
room. Those are published from the Versions dialog.
"""

import pytest
from fastapi.testclient import TestClient

#: A brief the research agent has somewhere to start from — see services/brief.py.
BRIEF = (
    "Order to cash across the depot network: where invoice matching and "
    "customer ETA calls cost finance and operations staff the most time."
)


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
    client.put(f"{base}/focus", json={"focus": BRIEF}, headers=headers)
    client.post(f"{base}/research/start", headers=headers)
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


def _versions(client: TestClient, ctx) -> list[dict]:  # type: ignore[no-untyped-def]
    return client.get(f"{ctx['base']}/versions", headers=ctx["headers"]).json()["data"]


def _join(client: TestClient, ctx):  # type: ignore[no-untyped-def]
    client.post(f"{ctx['base']}/live", headers=ctx["headers"])
    return client.post(
        "/api/v1/join",
        json={
            "join_code": ctx["workshop"]["join_code"],
            "name": "Dana",
            "email": "dana@acme.com",
        },
    )


def test_the_first_generated_version_is_published(client: TestClient, ctx) -> None:
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])

    assert _versions(client, ctx)[0]["enabled_at"] is not None


def test_an_attendee_sees_the_experience_as_soon_as_it_is_launched(
    client: TestClient, ctx
) -> None:
    """The whole point: Launched and open must mean there is something to look at."""
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])
    _join(client, ctx)

    response = client.get("/api/v1/session/content-url")

    assert response.status_code == 200


def test_a_later_version_does_not_publish_itself(client: TestClient, ctx) -> None:
    """An edit mid-session must not swap the document out from under the room."""
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])
    first = _versions(client, ctx)[0]

    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "shorten the opening", "version_id": first["id"]},
        headers=ctx["headers"],
    )

    versions = _versions(client, ctx)
    assert len(versions) == 2
    assert versions[0]["enabled_at"] is not None, "the published one stays published"
    assert versions[1]["enabled_at"] is None, "the new one waits to be made live"


def test_the_room_still_sees_the_published_version_after_an_edit(
    client: TestClient, ctx
) -> None:
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])
    first = _versions(client, ctx)[0]
    _join(client, ctx)
    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "shorten it", "version_id": first["id"]},
        headers=ctx["headers"],
    )

    seen = client.get("/api/v1/session/content-url").json()["data"]

    assert seen["ordinal"] == 1
    assert seen["has_next"] is False, "nothing new is published, so there is no Next"


def test_publishing_the_edit_is_what_moves_the_room_on(client: TestClient, ctx) -> None:
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])
    first = _versions(client, ctx)[0]
    _join(client, ctx)
    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "shorten it", "version_id": first["id"]},
        headers=ctx["headers"],
    )
    second = _versions(client, ctx)[1]

    client.post(f"{ctx['base']}/versions/{second['id']}/enable", headers=ctx["headers"])

    seen = client.get("/api/v1/session/content-url").json()["data"]
    assert seen["ordinal"] == 2


def test_reverting_to_an_earlier_version_takes_the_room_back(client: TestClient, ctx) -> None:
    """The organizer publishes a bad edit and wants the previous one back.

    This used to report success and change nothing: the room was served
    whichever enabled version had the highest ordinal, so once v2 was enabled
    v1 could never be reached again. A revert that silently fails mid-session
    is worse than no revert at all.
    """
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])
    first = _versions(client, ctx)[0]
    _join(client, ctx)
    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "shorten it", "version_id": first["id"]},
        headers=ctx["headers"],
    )
    second = _versions(client, ctx)[1]
    client.post(f"{ctx['base']}/versions/{second['id']}/enable", headers=ctx["headers"])

    client.post(f"{ctx['base']}/versions/{first['id']}/enable", headers=ctx["headers"])

    seen = client.get("/api/v1/session/content-url").json()["data"]
    assert seen["ordinal"] == 1, "the room is back on the version the organizer chose"
    assert seen["has_next"] is False, "there is nothing ahead of where the room is"


def test_the_facilitator_and_the_room_agree_on_what_is_live(
    client: TestClient, ctx
) -> None:
    """Two ways of asking 'what is live' must not answer differently."""
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])
    first = _versions(client, ctx)[0]
    _join(client, ctx)
    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "shorten it", "version_id": first["id"]},
        headers=ctx["headers"],
    )
    second = _versions(client, ctx)[1]
    client.post(f"{ctx['base']}/versions/{second['id']}/enable", headers=ctx["headers"])
    client.post(f"{ctx['base']}/versions/{first['id']}/enable", headers=ctx["headers"])

    live = client.get(f"{ctx['base']}/versions/live", headers=ctx["headers"]).json()["data"]
    seen = client.get("/api/v1/session/content-url").json()["data"]

    assert live["ordinal"] == seen["ordinal"] == 1


def test_a_hand_created_version_is_published_when_it_is_the_first(
    client: TestClient, ctx
) -> None:
    """The rule belongs to the version, not to the route that made it."""
    created = client.post(
        f"{ctx['base']}/versions",
        json={"html": "<!doctype html><html><body><p>Hand written</p></body></html>"},
        headers=ctx["headers"],
    ).json()["data"]

    assert created["enabled_at"] is not None
