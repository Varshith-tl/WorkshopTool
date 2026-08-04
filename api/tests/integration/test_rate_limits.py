"""Nothing bounded how fast a client could write.

Forty people in a room are polite. The endpoints that take writes from an
unauthenticated or self-asserted principal are not protected by that: `join`
takes a six-character code and a guess costs nothing, and every participant
write is reachable with a cookie anyone can obtain by joining.

The limits are deliberately far above what a person in a workshop does — a
participant hammering Vote is a participant, not an attacker, and being thrown
out of a session you paid to attend is worse than the load. They exist to stop
a script, not to police a room.
"""

import pytest
from fastapi.testclient import TestClient

from app.limits import JOIN_ATTEMPTS, PARTICIPANT_WRITES


@pytest.fixture(name="room")
def room_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    headers = {"X-Dev-User": user.email}
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers=headers,
    ).json()["data"]
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"
    client.post(f"{base}/live", headers=headers)
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


def _join(client: TestClient, room, email="dana@acme.com"):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/join",
        json={"join_code": room["workshop"]["join_code"], "name": "Dana", "email": email},
    )


# --- guessing at the door ---------------------------------------------------


def test_guessing_join_codes_is_cut_off(client: TestClient, room) -> None:
    """Six characters from a 32-letter alphabet is a billion, but not if you can try forever."""
    last = None
    for i in range(JOIN_ATTEMPTS + 5):
        last = client.post(
            "/api/v1/join",
            json={"join_code": "ZZZZZZ", "name": "X", "email": f"x{i}@nowhere.com"},
        )

    assert last is not None
    assert last.status_code == 429
    assert last.json()["error"]["code"] == "too_many_requests"


def test_the_refusal_says_when_to_come_back(client: TestClient, room) -> None:
    for i in range(JOIN_ATTEMPTS + 1):
        response = client.post(
            "/api/v1/join",
            json={"join_code": "ZZZZZZ", "name": "X", "email": f"x{i}@nowhere.com"},
        )

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


def test_a_real_attendee_is_not_caught_by_the_join_limit(client: TestClient, room) -> None:
    """Joining, backgrounding the tab, and rejoining a few times is normal."""
    for _ in range(5):
        assert _join(client, room).status_code == 200


# --- writing from a seat ----------------------------------------------------


def test_a_script_hammering_contributions_is_stopped(client: TestClient, room) -> None:
    _join(client, room)

    last = None
    for i in range(PARTICIPANT_WRITES + 5):
        last = client.post(
            "/api/v1/pain-points",
            json={"text": f"Spam {i}", "category": "pain_point"},
        )

    assert last is not None
    assert last.status_code == 429


def test_a_person_contributing_normally_is_not(client: TestClient, room) -> None:
    _join(client, room)

    for i in range(20):
        assert (
            client.post(
                "/api/v1/pain-points",
                json={"text": f"Contribution {i}", "category": "pain_point"},
            ).status_code
            == 201
        )


def test_one_seat_being_throttled_does_not_throttle_the_room(
    client: TestClient, room
) -> None:
    """The limit is per participant. One bad actor must not shut everyone else out."""
    # Same base_url as the fixture: the participant cookie carries __Host-,
    # which a client speaking plain http silently drops.
    noisy = TestClient(client.app, base_url="https://testserver")
    noisy.post(
        "/api/v1/join",
        json={"join_code": room["workshop"]["join_code"], "name": "Noisy", "email": "n@acme.com"},
    )
    for i in range(PARTICIPANT_WRITES + 2):
        noisy.post("/api/v1/pain-points", json={"text": f"Spam {i}", "category": "pain_point"})

    quiet = TestClient(client.app, base_url="https://testserver")
    quiet.post(
        "/api/v1/join",
        json={"join_code": room["workshop"]["join_code"], "name": "Quiet", "email": "q@acme.com"},
    )

    assert (
        quiet.post(
            "/api/v1/pain-points", json={"text": "One contribution", "category": "pain_point"}
        ).status_code
        == 201
    )


def test_reading_is_never_limited(client: TestClient, room) -> None:
    """The participant UI polls. Throttling a read would break the product to no end."""
    _join(client, room)

    for _ in range(PARTICIPANT_WRITES + 20):
        assert client.get("/api/v1/me").status_code == 200


# --- staff ------------------------------------------------------------------


def test_staff_writes_are_bounded_too(client: TestClient, room) -> None:
    """A facilitator does not create three hundred polls in a minute; a loop does."""
    last = None
    for i in range(PARTICIPANT_WRITES + 5):
        last = client.post(
            f"{room['base']}/polls",
            json={"question": f"Q{i}?", "options": ["A", "B"]},
            headers=room["headers"],
        )

    assert last is not None
    assert last.status_code == 429


def test_the_envelope_survives_a_refusal(client: TestClient, room) -> None:
    for i in range(JOIN_ATTEMPTS + 1):
        response = client.post(
            "/api/v1/join",
            json={"join_code": "ZZZZZZ", "name": "X", "email": f"x{i}@nowhere.com"},
        )

    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert set(body["error"]) >= {"code", "message"}


def test_a_whole_room_arriving_together_all_get_in(client: TestClient, room) -> None:
    """The bug this file exists to prevent.

    Forty people in a meeting room share one office address. The first version
    of the join limit counted every attempt, so the fortieth person was told to
    wait — locked out of a workshop they had travelled to, by a defence meant
    for a script. Only wrong codes are charged.
    """
    for i in range(JOIN_ATTEMPTS + 15):
        response = _join(client, room, email=f"seat{i:02d}@acme.com")
        assert response.status_code == 200, f"seat {i} was refused: {response.text}"


def test_guessing_still_runs_out_of_road_between_correct_joins(
    client: TestClient, room
) -> None:
    """Interleaving a valid code must not buy an attacker more guesses."""
    for i in range(JOIN_ATTEMPTS):
        client.post(
            "/api/v1/join",
            json={"join_code": "ZZZZZZ", "name": "X", "email": f"bad{i}@nowhere.com"},
        )
        if i % 5 == 0:
            _join(client, room, email=f"real{i}@acme.com")

    refused = client.post(
        "/api/v1/join",
        json={"join_code": "ZZZZZZ", "name": "X", "email": "last@nowhere.com"},
    )
    assert refused.status_code == 429
