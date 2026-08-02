"""Isolation on the live surfaces, for both principals.

test_tenancy_guard.py covers workspaces and workshops. The live-session
surfaces — polls, questions, exercises — are a second set of doors into the
same customer data, and each of them takes an id from the URL. An id from the
URL is exactly where tenancy holes live.

Two separations, not one:

  * staff from another workspace must not reach these at all
  * an attendee holding a valid seat in workshop A must not act on workshop B

The second is the easier one to get wrong, because the attendee IS
authenticated — just not for that room.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(name="two_rooms")
def two_rooms_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    """Two live workshops in two different workspaces."""
    rooms = {}
    for key, (name, email) in {
        "ours": ("Harborline", "harbor@tilicho.in"),
        "theirs": ("Globex", "globex@tilicho.in"),
    }.items():
        workspace, user = make_workspace(name, email)
        headers = {"X-Dev-User": user.email}
        workshop = client.post(
            f"/api/v1/workspaces/{workspace.id}/workshops",
            json={"title": f"{name} AI Day"},
            headers=headers,
        ).json()["data"]
        base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"
        client.post(f"{base}/live", headers=headers)
        rooms[key] = {"workspace": workspace, "workshop": workshop, "headers": headers,
                      "base": base}
    return rooms


def _poll(client: TestClient, room) -> dict:  # type: ignore[no-untyped-def]
    poll = client.post(
        f"{room['base']}/polls",
        json={"question": "Where?", "options": ["A", "B"]},
        headers=room["headers"],
    ).json()["data"]
    client.post(f"{room['base']}/polls/{poll['id']}/launch", headers=room["headers"])
    return client.get(f"{room['base']}/polls/{poll['id']}", headers=room["headers"]).json()["data"]


def _exercise(client: TestClient, room) -> dict:  # type: ignore[no-untyped-def]
    exercise = client.post(
        f"{room['base']}/exercises",
        json={
            "title": "Summarise",
            "instructions": "Paste a transcript.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
        headers=room["headers"],
    ).json()["data"]
    client.post(f"{room['base']}/exercises/{exercise['id']}/activate", headers=room["headers"])
    return exercise


def _join(client: TestClient, room, email="dana@acme.com"):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/join",
        json={"join_code": room["workshop"]["join_code"], "name": "Dana", "email": email},
    )


# --- staff from the wrong workspace ----------------------------------------


def test_staff_cannot_read_another_workspaces_polls(client: TestClient, two_rooms) -> None:
    _poll(client, two_rooms["ours"])

    response = client.get(
        f"{two_rooms['ours']['base']}/polls", headers=two_rooms["theirs"]["headers"]
    )

    assert response.status_code == 404, "404, not 403 — existence is tenant information"


def test_staff_cannot_read_another_workspaces_questions(client: TestClient, two_rooms) -> None:
    response = client.get(
        f"{two_rooms['ours']['base']}/questions", headers=two_rooms["theirs"]["headers"]
    )

    assert response.status_code == 404


def test_staff_cannot_read_another_workspaces_exercises(client: TestClient, two_rooms) -> None:
    _exercise(client, two_rooms["ours"])

    response = client.get(
        f"{two_rooms['ours']['base']}/exercises", headers=two_rooms["theirs"]["headers"]
    )

    assert response.status_code == 404


def test_staff_cannot_create_a_poll_in_another_workspace(client: TestClient, two_rooms) -> None:
    response = client.post(
        f"{two_rooms['ours']['base']}/polls",
        json={"question": "Theirs?", "options": ["A", "B"]},
        headers=two_rooms["theirs"]["headers"],
    )

    assert response.status_code == 404


def test_staff_cannot_read_another_workspaces_pain_points(
    client: TestClient, two_rooms
) -> None:
    _join(client, two_rooms["ours"])
    client.post("/api/v1/pain-points", json={"text": "Ours", "category": "pain_point"})

    response = client.get(
        f"{two_rooms['ours']['base']}/pain-points", headers=two_rooms["theirs"]["headers"]
    )

    assert response.status_code == 404


# --- an attendee of the wrong room -----------------------------------------


def test_an_attendee_cannot_vote_in_another_workshops_poll(
    client: TestClient, two_rooms
) -> None:
    """The seat is real. It is just not a seat in that room."""
    theirs = _poll(client, two_rooms["theirs"])
    _join(client, two_rooms["ours"])

    response = client.post(
        f"/api/v1/polls/{theirs['id']}/vote",
        json={"option_id": theirs["options"][0]["id"]},
    )

    assert response.status_code in (403, 404)


def test_an_attendee_cannot_reflect_on_another_workshops_exercise(
    client: TestClient, two_rooms
) -> None:
    theirs = _exercise(client, two_rooms["theirs"])
    _join(client, two_rooms["ours"])

    response = client.post(
        f"/api/v1/session/exercises/{theirs['id']}/reflection",
        json={"what_i_tried": "x", "what_i_noticed": "y"},
    )

    assert response.status_code in (403, 404)


def test_an_attendee_cannot_score_another_workshops_opportunity(
    client: TestClient, two_rooms
) -> None:
    theirs = client.post(
        f"{two_rooms['theirs']['base']}/opportunities",
        json={"title": "Theirs", "summary": "Not yours."},
        headers=two_rooms["theirs"]["headers"],
    ).json()["data"]
    _join(client, two_rooms["ours"])

    response = client.post(
        f"/api/v1/session/opportunities/{theirs['id']}/scores",
        json={
            "scores": {
                d: 4
                for d in (
                    "business_value",
                    "strategic_alignment",
                    "technical_feasibility",
                    "organizational_readiness",
                    "risk",
                    "expected_impact",
                )
            }
        },
    )

    assert response.status_code in (403, 404)


def test_an_attendee_only_sees_their_own_rooms_polls(client: TestClient, two_rooms) -> None:
    _poll(client, two_rooms["theirs"])
    _join(client, two_rooms["ours"])

    assert client.get("/api/v1/session/polls").json()["data"] == []


def test_an_attendee_only_sees_their_own_rooms_exercises(client: TestClient, two_rooms) -> None:
    _exercise(client, two_rooms["theirs"])
    _join(client, two_rooms["ours"])

    assert client.get("/api/v1/session/exercises").json()["data"] == []


def test_a_question_lands_in_the_room_it_was_asked_in(client: TestClient, two_rooms) -> None:
    _join(client, two_rooms["ours"])
    client.post("/api/v1/questions", json={"text": "Ours"})

    theirs = client.get(
        f"{two_rooms['theirs']['base']}/questions", headers=two_rooms["theirs"]["headers"]
    ).json()["data"]

    assert theirs == []
