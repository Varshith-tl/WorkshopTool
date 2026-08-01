"""Live-session interaction: polls and Q&A.

Polls are facilitator-controlled: created, launched, then revealed. Participants
can only vote while a poll is open, and results stay hidden until the facilitator
reveals them — otherwise the first answer anchors the room.

Q&A is a separate surface from polls, per the product mind map.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(name="session_ctx")
def session_ctx_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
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
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"
    return {"workshop": workshop, "workspace": workspace, "headers": headers, "base": base}


# --- polls -----------------------------------------------------------------


def _make_poll(client: TestClient, ctx, question="Where does AI help most?") -> dict:
    return client.post(
        f"{ctx['base']}/polls",
        json={"question": question, "options": ["Finance", "Operations", "Support"]},
        headers=ctx["headers"],
    ).json()["data"]


def test_facilitator_creates_a_poll_in_draft(client: TestClient, session_ctx) -> None:
    poll = _make_poll(client, session_ctx)

    assert poll["status"] == "draft"
    assert [o["label"] for o in poll["options"]] == ["Finance", "Operations", "Support"]


def test_a_poll_needs_at_least_two_options(client: TestClient, session_ctx) -> None:
    response = client.post(
        f"{session_ctx['base']}/polls",
        json={"question": "One?", "options": ["Only"]},
        headers=session_ctx["headers"],
    )

    assert response.status_code == 422


def test_participants_cannot_vote_before_launch(client: TestClient, session_ctx) -> None:
    poll = _make_poll(client, session_ctx)

    response = client.post(
        f"/api/v1/polls/{poll['id']}/vote", json={"option_id": poll["options"][0]["id"]}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "poll_not_open"


def test_participant_votes_once_a_poll_is_open(client: TestClient, session_ctx) -> None:
    poll = _make_poll(client, session_ctx)
    client.post(f"{session_ctx['base']}/polls/{poll['id']}/launch", headers=session_ctx["headers"])

    response = client.post(
        f"/api/v1/polls/{poll['id']}/vote", json={"option_id": poll["options"][0]["id"]}
    )

    assert response.status_code == 200


def test_voting_twice_replaces_the_earlier_vote(client: TestClient, session_ctx) -> None:
    poll = _make_poll(client, session_ctx)
    client.post(f"{session_ctx['base']}/polls/{poll['id']}/launch", headers=session_ctx["headers"])

    client.post(f"/api/v1/polls/{poll['id']}/vote", json={"option_id": poll["options"][0]["id"]})
    client.post(f"/api/v1/polls/{poll['id']}/vote", json={"option_id": poll["options"][1]["id"]})

    results = client.get(
        f"{session_ctx['base']}/polls/{poll['id']}", headers=session_ctx["headers"]
    ).json()["data"]
    counts = {o["label"]: o["votes"] for o in results["options"]}
    assert counts == {"Finance": 0, "Operations": 1, "Support": 0}


def test_participants_do_not_see_counts_until_revealed(client: TestClient, session_ctx) -> None:
    poll = _make_poll(client, session_ctx)
    client.post(f"{session_ctx['base']}/polls/{poll['id']}/launch", headers=session_ctx["headers"])
    client.post(f"/api/v1/polls/{poll['id']}/vote", json={"option_id": poll["options"][0]["id"]})

    hidden = client.get("/api/v1/session/polls").json()["data"][0]
    assert all("votes" not in o for o in hidden["options"]), "counts leak before reveal"

    client.post(f"{session_ctx['base']}/polls/{poll['id']}/reveal", headers=session_ctx["headers"])
    shown = client.get("/api/v1/session/polls").json()["data"][0]
    assert shown["options"][0]["votes"] == 1


def test_voting_for_an_option_from_another_poll_is_rejected(
    client: TestClient, session_ctx
) -> None:
    first = _make_poll(client, session_ctx)
    second = _make_poll(client, session_ctx, question="Second?")
    client.post(f"{session_ctx['base']}/polls/{first['id']}/launch", headers=session_ctx["headers"])

    response = client.post(
        f"/api/v1/polls/{first['id']}/vote", json={"option_id": second["options"][0]["id"]}
    )

    assert response.status_code == 422


# --- questions -------------------------------------------------------------


def test_participant_asks_a_question(client: TestClient, session_ctx) -> None:
    response = client.post("/api/v1/questions", json={"text": "How do we handle data residency?"})

    assert response.status_code == 201
    assert response.json()["data"]["status"] == "open"


def test_facilitator_sees_and_triages_questions(client: TestClient, session_ctx) -> None:
    created = client.post("/api/v1/questions", json={"text": "What about data residency?"}).json()[
        "data"
    ]

    listed = client.get(f"{session_ctx['base']}/questions", headers=session_ctx["headers"])
    assert len(listed.json()["data"]) == 1

    answered = client.post(
        f"{session_ctx['base']}/questions/{created['id']}/status",
        json={"status": "answered"},
        headers=session_ctx["headers"],
    )
    assert answered.json()["data"]["status"] == "answered"


def test_question_status_must_be_known(client: TestClient, session_ctx) -> None:
    created = client.post("/api/v1/questions", json={"text": "Q"}).json()["data"]

    response = client.post(
        f"{session_ctx['base']}/questions/{created['id']}/status",
        json={"status": "banished"},
        headers=session_ctx["headers"],
    )

    assert response.status_code == 422


def test_asking_without_joining_is_rejected(client: TestClient) -> None:
    assert client.post("/api/v1/questions", json={"text": "Sneaky"}).status_code == 401


# --- the Next button -------------------------------------------------------


def test_participant_is_told_when_a_later_version_exists(client: TestClient, session_ctx) -> None:
    base = session_ctx["base"]
    headers = session_ctx["headers"]
    v1 = client.post(
        f"{base}/versions", json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]
    client.post(f"{base}/versions/{v1['id']}/enable", headers=headers)

    before = client.get("/api/v1/session/document").json()["data"]
    assert before["has_next"] is False

    v2 = client.post(
        f"{base}/versions", json={"html": "<h1>Two</h1>", "kind": "executive"}, headers=headers
    ).json()["data"]
    client.post(f"{base}/versions/{v2['id']}/enable", headers=headers)

    after = client.get(f"/api/v1/session/document?ordinal={before['ordinal']}").json()["data"]
    assert after["has_next"] is True
