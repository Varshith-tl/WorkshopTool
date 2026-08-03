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


def _ask(client: TestClient, *texts: str) -> None:
    for text in texts:
        client.post("/api/v1/questions", json={"text": text})


def test_the_room_can_see_what_the_room_asked(client: TestClient, session_ctx) -> None:
    """Q&A was write-only: an attendee could ask and never see it land, so the
    same question arrived four times."""
    _ask(client, "What about data residency?")

    listed = client.get("/api/v1/session/questions")

    assert listed.status_code == 200
    assert [q["text"] for q in listed.json()["data"]] == ["What about data residency?"]


def test_the_room_reads_questions_first_asked_first(client: TestClient, session_ctx) -> None:
    _ask(client, "First", "Second", "Third")

    texts = [q["text"] for q in client.get("/api/v1/session/questions").json()["data"]]

    assert texts == ["First", "Second", "Third"]


def test_the_facilitator_answers_in_the_order_they_were_asked(
    client: TestClient, session_ctx
) -> None:
    """First submitted, first served. Newest-first meant the opposite."""
    _ask(client, "First", "Second", "Third")

    listed = client.get(f"{session_ctx['base']}/questions", headers=session_ctx["headers"])

    assert [q["text"] for q in listed.json()["data"]] == ["First", "Second", "Third"]


def test_paging_questions_walks_forward_without_repeating_or_skipping(
    client: TestClient, session_ctx
) -> None:
    """Forty people in a room submit inside the same second — the cursor has to
    break ties the same way the ordering does, or a question is lost."""
    _ask(client, *[f"Q{n:02d}" for n in range(12)])
    base = f"{session_ctx['base']}/questions"

    first = client.get(f"{base}?limit=5", headers=session_ctx["headers"]).json()["data"]
    last = first[-1]
    second = client.get(
        f"{base}?limit=5&after={last['created_at']}&after_id={last['id']}",
        headers=session_ctx["headers"],
    ).json()["data"]

    assert [q["text"] for q in first] == [f"Q{n:02d}" for n in range(5)]
    assert [q["text"] for q in second] == [f"Q{n:02d}" for n in range(5, 10)]


def test_a_dismissed_question_leaves_the_room_but_not_the_record(
    client: TestClient, session_ctx
) -> None:
    """The facilitator's own list keeps everything; the room stops seeing what
    was ruled out, or dismissing a question would achieve nothing."""
    created = client.post("/api/v1/questions", json={"text": "Off topic"}).json()["data"]

    client.post(
        f"{session_ctx['base']}/questions/{created['id']}/status",
        json={"status": "dismissed"},
        headers=session_ctx["headers"],
    )

    assert client.get("/api/v1/session/questions").json()["data"] == []
    kept = client.get(f"{session_ctx['base']}/questions", headers=session_ctx["headers"])
    assert len(kept.json()["data"]) == 1


def test_an_answered_question_stays_visible_to_the_room(client: TestClient, session_ctx) -> None:
    created = client.post("/api/v1/questions", json={"text": "Answered live"}).json()["data"]

    client.post(
        f"{session_ctx['base']}/questions/{created['id']}/status",
        json={"status": "answered"},
        headers=session_ctx["headers"],
    )

    seen = client.get("/api/v1/session/questions").json()["data"]
    assert [q["status"] for q in seen] == ["answered"]


def test_the_room_only_sees_its_own_workshop_questions(
    client: TestClient, session_ctx, make_workspace
) -> None:
    other_ws, other_user = make_workspace("Rival", "rival@tilicho.in")
    other = client.post(
        f"/api/v1/workspaces/{other_ws.id}/workshops",
        json={"title": "Rival day"},
        headers={"X-Dev-User": other_user.email},
    ).json()["data"]
    client.post(
        f"/api/v1/workspaces/{other_ws.id}/workshops/{other['id']}/live",
        headers={"X-Dev-User": other_user.email},
    )
    _ask(client, "Ours")

    # Joining the other workshop replaces the participant cookie.
    client.post(
        "/api/v1/join",
        json={"join_code": other["join_code"], "name": "Spy", "email": "spy@rival.com"},
    )

    assert client.get("/api/v1/session/questions").json()["data"] == []


# --- the Next button -------------------------------------------------------


def test_publishing_the_analysis_is_not_by_itself_a_next(
    client: TestClient, session_ctx
) -> None:
    """Building stage two is preparation. Allow is the decision — see
    test_stage_gate.py for the whole of it."""
    base = session_ctx["base"]
    headers = session_ctx["headers"]
    v1 = client.post(
        f"{base}/versions", json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]
    client.post(f"{base}/versions/{v1['id']}/enable", headers=headers)
    assert client.get("/api/v1/session/document").json()["data"]["has_next"] is False

    v2 = client.post(
        f"{base}/versions", json={"html": "<h1>Two</h1>", "kind": "executive"}, headers=headers
    ).json()["data"]
    client.post(f"{base}/versions/{v2['id']}/enable", headers=headers)

    assert client.get("/api/v1/session/document").json()["data"]["has_next"] is False

    client.put(f"{base}/stage-gate", json={"gate": "allowed"}, headers=headers)

    assert client.get("/api/v1/session/document").json()["data"]["has_next"] is True


def test_closing_a_question_is_announced(client: TestClient, session_ctx) -> None:
    """Every phone in the room is showing that question as open. Marking it
    answered has to reach them, or the queue only looks right on the laptop."""
    created = client.post("/api/v1/questions", json={"text": "Reaches the room?"}).json()["data"]

    client.post(
        f"{session_ctx['base']}/questions/{created['id']}/status",
        json={"status": "answered"},
        headers=session_ctx["headers"],
    )

    events = client.get(f"{session_ctx['base']}/events", headers=session_ctx["headers"]).json()[
        "data"
    ]
    answered = [e for e in events["events"] if e["kind"] == "question.answered"]
    assert answered, "the room is never told"
    assert answered[-1]["payload"]["status"] == "answered"


def test_dismissing_a_question_is_announced_too(client: TestClient, session_ctx) -> None:
    """It disappears from the room's list, so they have to be told to re-read."""
    created = client.post("/api/v1/questions", json={"text": "Off topic"}).json()["data"]

    client.post(
        f"{session_ctx['base']}/questions/{created['id']}/status",
        json={"status": "dismissed"},
        headers=session_ctx["headers"],
    )

    events = client.get(f"{session_ctx['base']}/events", headers=session_ctx["headers"]).json()[
        "data"
    ]
    assert any(e["kind"] == "question.answered" for e in events["events"])
