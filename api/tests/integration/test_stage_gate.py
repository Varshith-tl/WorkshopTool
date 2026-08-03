"""Moving the room from the presentation to the analysis.

The workshop has two stages: the presentation the AI built, and the grouped
pain points with their economics. The organizer walks into the second one
first, on their own, to see what the room is about to see. Only when they press
Allow does the room get a Next button.

Two failures matter more than the rest. If the room can move before the
organizer is ready, the facilitator is presenting to people who have already
skipped ahead. And if someone who joins late lands straight in the analysis,
they never see the presentation at all — which used to happen, because "next"
meant "whichever enabled version has the highest ordinal".
"""

import pytest
from fastapi.testclient import TestClient

#: A brief the research agent has somewhere to start from — see services/brief.py.
BRIEF = (
    "Order to cash across the depot network: where invoice matching and "
    "customer ETA calls cost finance and operations staff the most time."
)


@pytest.fixture(name="room")
def room_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Harborline", "consultant@tilicho.in")
    headers = {"X-Dev-User": user.email}
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Enterprise AI Discovery"},
        headers=headers,
    ).json()["data"]
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"
    client.put(f"{base}/focus", json={"focus": BRIEF}, headers=headers)
    client.post(f"{base}/research/start", headers=headers)
    client.post(f"{base}/experience/generate", headers=headers)
    client.post(f"{base}/live", headers=headers)
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


def _join(client: TestClient, room, name="Dana"):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/join",
        json={
            "join_code": room["workshop"]["join_code"],
            "name": name,
            "email": f"{name.lower()}@harborline.com",
        },
    )


def _build_the_analysis(client: TestClient, room) -> dict:  # type: ignore[no-untyped-def]
    """Everything that has to happen before there is a second stage at all."""
    _join(client, room, "Ann")
    client.post(
        "/api/v1/pain-points",
        json={"text": "Invoice matching is manual every month", "category": "pain_point"},
    )
    client.post(f"{room['base']}/cluster", headers=room["headers"])
    client.post(f"{room['base']}/experience/opportunities", headers=room["headers"])
    versions = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"]
    executive = next(v for v in versions if v["kind"] == "executive")
    client.post(f"{room['base']}/versions/{executive['id']}/enable", headers=room["headers"])
    return executive


def _allow(client: TestClient, room):  # type: ignore[no-untyped-def]
    return client.put(
        f"{room['base']}/stage-gate", json={"gate": "allowed"}, headers=room["headers"]
    )


# --- the gate ---------------------------------------------------------------


def test_a_workshop_starts_with_the_room_held_at_the_presentation(
    client: TestClient, room
) -> None:
    workshop = client.get(room["base"], headers=room["headers"]).json()["data"]

    assert workshop["stage_gate"] == "locked"


def test_the_room_has_no_next_until_the_organizer_allows_it(client: TestClient, room) -> None:
    _build_the_analysis(client, room)
    _join(client, room, "Late")

    seen = client.get("/api/v1/session/content-url").json()["data"]

    assert seen["has_next"] is False, "the analysis exists, but nobody said go"


def test_allow_is_what_gives_the_room_a_next(client: TestClient, room) -> None:
    _build_the_analysis(client, room)
    _join(client, room, "Dana")

    _allow(client, room)

    seen = client.get("/api/v1/session/content-url").json()["data"]
    assert seen["has_next"] is True


def test_the_organizer_can_take_it_back(client: TestClient, room) -> None:
    """Allowed too early, in front of everyone. It has to be undoable."""
    _build_the_analysis(client, room)
    _allow(client, room)
    _join(client, room, "Dana")

    client.put(f"{room['base']}/stage-gate", json={"gate": "locked"}, headers=room["headers"])

    assert client.get("/api/v1/session/content-url").json()["data"]["has_next"] is False


def test_an_unknown_gate_is_refused(client: TestClient, room) -> None:
    response = client.put(
        f"{room['base']}/stage-gate", json={"gate": "whenever"}, headers=room["headers"]
    )

    assert response.status_code == 422


def test_allowing_before_there_is_anything_to_move_to_is_refused(
    client: TestClient, room
) -> None:
    """Otherwise the room gets a Next that leads nowhere."""
    response = _allow(client, room)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_analysis"


# --- where each person lands ------------------------------------------------


def test_someone_who_joins_late_still_starts_at_the_presentation(
    client: TestClient, room
) -> None:
    """Open question 3, settled. Arriving after Allow must not skip the workshop."""
    _build_the_analysis(client, room)
    _allow(client, room)

    _join(client, room, "Late")

    seen = client.get("/api/v1/session/content-url").json()["data"]
    assert seen["kind"] == "primary"
    assert seen["has_next"] is True, "they can follow the room forward, but on their own feet"


def test_pressing_next_moves_an_attendee_to_the_analysis(client: TestClient, room) -> None:
    _build_the_analysis(client, room)
    _allow(client, room)
    _join(client, room, "Dana")

    seen = client.get("/api/v1/session/content-url?stage=analysis").json()["data"]

    assert seen["kind"] == "executive"
    assert seen["has_next"] is False, "there is nothing after the analysis"


def test_an_attendee_cannot_walk_into_the_analysis_early(client: TestClient, room) -> None:
    """The gate has to hold on the route, not only on whether a button renders."""
    _build_the_analysis(client, room)
    _join(client, room, "Keen")

    response = client.get("/api/v1/session/content-url?stage=analysis")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "stage_locked"


def test_the_organizer_walks_in_ahead_of_the_room(client: TestClient, room) -> None:
    """Next is always available to the organizer — that is the whole point of
    having a separate Allow."""
    executive = _build_the_analysis(client, room)

    response = client.get(
        f"{room['base']}/versions/{executive['id']}/content-url", headers=room["headers"]
    )

    assert response.status_code == 200


# --- the two stages stay distinct -------------------------------------------


def test_publishing_the_analysis_does_not_move_the_room_off_the_presentation(
    client: TestClient, room
) -> None:
    """Enabling the second document used to drag everyone into it at once,
    because the room was served whichever version had the highest ordinal."""
    _join(client, room, "Dana")
    _build_the_analysis(client, room)

    seen = client.get("/api/v1/session/content-url").json()["data"]

    assert seen["kind"] == "primary"


def test_the_workshop_says_which_document_is_which(client: TestClient, room) -> None:
    _build_the_analysis(client, room)

    workshop = client.get(room["base"], headers=room["headers"]).json()["data"]

    assert workshop["live_version_id"] is not None
    assert workshop["analysis_version_id"] is not None
    assert workshop["live_version_id"] != workshop["analysis_version_id"]


def test_editing_the_presentation_never_becomes_the_analysis(client: TestClient, room) -> None:
    """A version's kind decides which stage it belongs to, so a re-generated
    presentation cannot quietly take the analysis slot."""
    _build_the_analysis(client, room)
    before = client.get(room["base"], headers=room["headers"]).json()["data"]
    versions = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"]
    primary = next(v for v in versions if v["kind"] == "primary")

    client.post(f"{room['base']}/versions/{primary['id']}/enable", headers=room["headers"])

    after = client.get(room["base"], headers=room["headers"]).json()["data"]
    assert after["analysis_version_id"] == before["analysis_version_id"]
    assert after["live_version_id"] == primary["id"]


def test_opening_the_gate_is_announced_to_the_room(client: TestClient, room) -> None:
    """The room should not wait on a poll to find out it may move. Spec 15.05
    gives this three seconds."""
    _build_the_analysis(client, room)

    _allow(client, room)

    events = client.get(f"{room['base']}/events", headers=room["headers"]).json()["data"]
    assert any(e["kind"] == "stage.gate" for e in events["events"])


def test_closing_the_gate_is_announced_too(client: TestClient, room) -> None:
    _build_the_analysis(client, room)
    _allow(client, room)

    client.put(f"{room['base']}/stage-gate", json={"gate": "locked"}, headers=room["headers"])

    events = client.get(f"{room['base']}/events", headers=room["headers"]).json()["data"]
    gates = [e for e in events["events"] if e["kind"] == "stage.gate"]
    assert gates[-1]["payload"]["gate"] == "locked"
