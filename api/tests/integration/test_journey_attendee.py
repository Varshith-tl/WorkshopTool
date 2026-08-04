"""The same workshop from a seat in the room.

An attendee is a different principal from staff: no account, no password, no
workspace id, and a signed cookie scoped to one workshop. Almost everything
they can do is gated on something the facilitator controls, so these tests
mostly assert what an attendee CANNOT see yet — an open poll's counts before
the reveal, an exercise before it is activated, a room outside its hours.

The facilitator here is scaffolding. The assertions are all about the seat.
"""

import pytest
from fastapi.testclient import TestClient

#: A brief the research agent has somewhere to start from — see services/brief.py.
BRIEF = (
    "Order to cash across the depot network: where invoice matching and "
    "customer ETA calls cost finance and operations staff the most time."
)

# The six the API actually accepts — see schemas.Dimension.
DIMENSIONS = [
    "business_value",
    "strategic_alignment",
    "technical_feasibility",
    "organizational_readiness",
    "risk",
    "expected_impact",
]


@pytest.fixture(name="room")
def room_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    """A workshop that is generated, launched and open — the moment doors open."""
    workspace, user = make_workspace("Harborline Logistics", "consultant@tilicho.in")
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


def _join(client: TestClient, room, name="Dana", email="dana@harborline.com"):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/join",
        json={"join_code": room["workshop"]["join_code"], "name": name, "email": email},
    )


# --- getting in -------------------------------------------------------------


def test_the_code_is_all_an_attendee_needs(client: TestClient, room) -> None:
    """No account, no password, no workspace id — Technical PRD §4.1."""
    response = _join(client, room)

    assert response.status_code == 200
    assert response.json()["data"]["name"] == "Dana"


def test_a_wrong_code_gets_nothing(client: TestClient, room) -> None:
    response = client.post(
        "/api/v1/join", json={"join_code": "ZZZZZZ", "name": "D", "email": "d@x.com"}
    )

    assert response.status_code == 404


def test_coming_back_on_another_device_is_the_same_person(client: TestClient, room) -> None:
    first = _join(client, room).json()["data"]

    again = _join(client, room).json()["data"]

    assert again["id"] == first["id"], "so their contributions stay theirs"


def test_nothing_works_without_joining(client: TestClient, room) -> None:
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/session/content-url").status_code == 401
    assert (
        client.post(
            "/api/v1/pain-points", json={"text": "x", "category": "pain_point"}
        ).status_code
        == 401
    )


# --- the gate, before the workshop -----------------------------------------


def test_an_attendee_can_contribute_before_seeing_anything(client: TestClient, room) -> None:
    """The pain-point gate comes before the experience, per the product PRD."""
    _join(client, room)

    response = client.post(
        "/api/v1/pain-points",
        json={"text": "Month-end close takes nine days", "category": "pain_point"},
    )

    assert response.status_code == 201


def test_an_attendee_sees_their_own_contributions_and_only_those(
    client: TestClient, room
) -> None:
    _join(client, room)
    client.post("/api/v1/pain-points", json={"text": "Mine", "category": "pain_point"})
    _join(client, room, name="Sam", email="sam@harborline.com")
    client.post("/api/v1/pain-points", json={"text": "Theirs", "category": "pain_point"})

    mine = client.get("/api/v1/pain-points/mine").json()["data"]

    assert [p["text"] for p in mine] == ["Theirs"], "the current seat, not the room"


# --- the workshop itself ----------------------------------------------------


def test_the_room_gets_the_document_from_the_content_host(client: TestClient, room) -> None:
    """Never raw HTML: the document is rendered on an origin that cannot reach us."""
    _join(client, room)

    seen = client.get("/api/v1/session/content-url").json()["data"]

    assert seen["ordinal"] == 1
    assert "/v/" in seen["url"] and "token=" in seen["url"]


def test_the_room_does_not_move_until_the_facilitator_publishes(
    client: TestClient, room
) -> None:
    _join(client, room)
    first = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"][0]
    client.post(
        f"{room['base']}/edit",
        json={"instruction": "Shorten it", "version_id": first["id"]},
        headers=room["headers"],
    )

    seen = client.get("/api/v1/session/content-url").json()["data"]

    assert seen["ordinal"] == 1
    assert seen["has_next"] is False, "no Next button for something nobody published"


def test_publishing_an_edit_swaps_the_document_without_asking_anyone_to_move(
    client: TestClient, room
) -> None:
    """An edit is a correction to the workshop the room is already in, not a
    new place to go. It used to raise a Next, which asked the room to press a
    button to stay exactly where they were."""
    _join(client, room)
    first = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"][0]
    client.post(
        f"{room['base']}/edit",
        json={"instruction": "Shorten it", "version_id": first["id"]},
        headers=room["headers"],
    )
    second = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"][1]

    client.post(f"{room['base']}/versions/{second['id']}/enable", headers=room["headers"])

    seen = client.get("/api/v1/session/content-url").json()["data"]
    assert seen["ordinal"] == 2, "the room gets the corrected document"
    assert seen["has_next"] is False, "and is not asked to go anywhere"


# --- polls ------------------------------------------------------------------


def _poll(client: TestClient, room, launch=False) -> dict:  # type: ignore[no-untyped-def]
    poll = client.post(
        f"{room['base']}/polls",
        json={"question": "Where does AI help most?", "options": ["Finance", "Ops"]},
        headers=room["headers"],
    ).json()["data"]
    if launch:
        client.post(f"{room['base']}/polls/{poll['id']}/launch", headers=room["headers"])
    return poll


def test_an_attendee_does_not_see_a_poll_that_has_not_been_launched(
    client: TestClient, room
) -> None:
    _join(client, room)
    _poll(client, room)

    assert client.get("/api/v1/session/polls").json()["data"] == []


def test_an_attendee_votes_once_the_poll_is_open(client: TestClient, room) -> None:
    _join(client, room)
    poll = _poll(client, room, launch=True)
    option = client.get(f"{room['base']}/polls/{poll['id']}", headers=room["headers"]).json()[
        "data"
    ]["options"][0]

    response = client.post(
        f"/api/v1/polls/{poll['id']}/vote", json={"option_id": option["id"]}
    )

    assert response.status_code in (200, 201)


def test_changing_your_mind_replaces_your_vote_rather_than_adding_one(
    client: TestClient, room
) -> None:
    _join(client, room)
    poll = _poll(client, room, launch=True)
    options = client.get(f"{room['base']}/polls/{poll['id']}", headers=room["headers"]).json()[
        "data"
    ]["options"]
    client.post(f"/api/v1/polls/{poll['id']}/vote", json={"option_id": options[0]["id"]})

    client.post(f"/api/v1/polls/{poll['id']}/vote", json={"option_id": options[1]["id"]})

    counted = client.get(f"{room['base']}/polls", headers=room["headers"]).json()["data"][0]
    assert sum(o["votes"] for o in counted["options"]) == 1


def test_the_room_cannot_see_the_counts_until_the_facilitator_reveals_them(
    client: TestClient, room
) -> None:
    """Otherwise the first answer anchors everyone else's."""
    _join(client, room)
    poll = _poll(client, room, launch=True)
    options = client.get(f"{room['base']}/polls/{poll['id']}", headers=room["headers"]).json()[
        "data"
    ]["options"]
    client.post(f"/api/v1/polls/{poll['id']}/vote", json={"option_id": options[0]["id"]})

    seen = client.get("/api/v1/session/polls").json()["data"][0]

    assert all("votes" not in o or o["votes"] is None for o in seen["options"])


def test_the_counts_appear_when_the_facilitator_reveals(client: TestClient, room) -> None:
    _join(client, room)
    poll = _poll(client, room, launch=True)
    options = client.get(f"{room['base']}/polls/{poll['id']}", headers=room["headers"]).json()[
        "data"
    ]["options"]
    client.post(f"/api/v1/polls/{poll['id']}/vote", json={"option_id": options[0]["id"]})

    client.post(f"{room['base']}/polls/{poll['id']}/reveal", headers=room["headers"])

    seen = client.get("/api/v1/session/polls").json()["data"][0]
    assert sum(o["votes"] for o in seen["options"]) == 1


# --- questions --------------------------------------------------------------


def test_an_attendee_can_ask_a_question(client: TestClient, room) -> None:
    _join(client, room)

    response = client.post(
        "/api/v1/questions", json={"text": "How does this handle our SAP data?"}
    )

    assert response.status_code == 201


def test_the_facilitator_sees_the_question_immediately(client: TestClient, room) -> None:
    _join(client, room)
    client.post("/api/v1/questions", json={"text": "How does this handle our SAP data?"})

    asked = client.get(f"{room['base']}/questions", headers=room["headers"]).json()["data"]

    assert [q["text"] for q in asked] == ["How does this handle our SAP data?"]
    assert asked[0]["status"] == "open"


# --- the AI lab -------------------------------------------------------------


def _exercise(client: TestClient, room, activate=False) -> dict:  # type: ignore[no-untyped-def]
    exercise = client.post(
        f"{room['base']}/exercises",
        json={
            "title": "Summarise a meeting",
            "instructions": "Paste a transcript into Gemini.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
        headers=room["headers"],
    ).json()["data"]
    if activate:
        client.post(f"{room['base']}/exercises/{exercise['id']}/activate", headers=room["headers"])
    return exercise


def test_an_attendee_only_sees_exercises_the_facilitator_has_started(
    client: TestClient, room
) -> None:
    _join(client, room)
    _exercise(client, room)

    assert client.get("/api/v1/session/exercises").json()["data"] == []


def test_an_attendee_records_what_they_found(client: TestClient, room) -> None:
    _join(client, room)
    exercise = _exercise(client, room, activate=True)

    response = client.post(
        f"/api/v1/session/exercises/{exercise['id']}/reflection",
        json={
            "what_i_tried": "Pasted a standup transcript",
            "what_i_noticed": "It found the owners but missed the dates",
            "where_it_applies": "Weekly ops review",
        },
    )

    assert response.status_code == 201


def test_the_lab_never_proxies_a_prompt_through_tilicho(client: TestClient, room) -> None:
    """Participants use Google signed in as themselves — Technical PRD §10."""
    _join(client, room)
    _exercise(client, room, activate=True)

    exercise = client.get("/api/v1/session/exercises").json()["data"][0]

    assert exercise["deep_link"].startswith("https://gemini.google.com")


# --- scoring ----------------------------------------------------------------


def test_an_attendee_scores_the_backlog(client: TestClient, room) -> None:
    _join(client, room)
    opportunity = client.post(
        f"{room['base']}/opportunities",
        json={"title": "Automate invoice matching", "summary": "From the room."},
        headers=room["headers"],
    ).json()["data"]

    response = client.post(
        f"/api/v1/session/opportunities/{opportunity['id']}/scores",
        json={"scores": {d: 4 for d in DIMENSIONS}},
    )

    assert response.status_code in (200, 201)


def test_the_facilitator_can_overrule_the_room(client: TestClient, room) -> None:
    _join(client, room)
    opportunity = client.post(
        f"{room['base']}/opportunities",
        json={"title": "Automate invoice matching", "summary": "From the room."},
        headers=room["headers"],
    ).json()["data"]
    client.post(
        f"/api/v1/session/opportunities/{opportunity['id']}/scores",
        json={"scores": {d: 1 for d in DIMENSIONS}},
    )

    client.post(
        f"{room['base']}/opportunities/{opportunity['id']}/scores",
        json={"scores": {d: 5 for d in DIMENSIONS}},
        headers=room["headers"],
    )

    scored = client.get(
        f"{room['base']}/opportunities/{opportunity['id']}", headers=room["headers"]
    ).json()["data"]
    assert scored["score"] and scored["score"] > 4


# --- the room closing under them -------------------------------------------


def test_everything_stops_when_the_facilitator_closes_the_room(
    client: TestClient, room
) -> None:
    """Not only "no new arrivals" — the seats already taken go quiet too."""
    _join(client, room)
    client.put(
        f"{room['base']}/admission", json={"admission": "disabled"}, headers=room["headers"]
    )

    assert client.get("/api/v1/me").status_code == 409
    assert client.get("/api/v1/session/content-url").status_code == 409
    assert client.get("/api/v1/session/polls").status_code == 409
    assert client.get("/api/v1/session/exercises").status_code == 409
    assert (
        client.post(
            "/api/v1/pain-points", json={"text": "late", "category": "pain_point"}
        ).status_code
        == 409
    )
    assert client.post("/api/v1/questions", json={"text": "late?"}).status_code == 409


def test_the_gate_is_recorded_apart_from_what_came_later(client: TestClient, room) -> None:
    """Said before seeing anything, or after — the backlog reads differently."""
    _join(client, room)

    before = client.post(
        "/api/v1/pain-points",
        json={"text": "Said at the door", "category": "pain_point", "source": "pre_gate"},
    ).json()["data"]
    during = client.post(
        "/api/v1/pain-points",
        json={"text": "Said mid-session", "category": "pain_point", "source": "floating"},
    ).json()["data"]

    assert before["source"] == "pre_gate"
    assert during["source"] == "floating"
