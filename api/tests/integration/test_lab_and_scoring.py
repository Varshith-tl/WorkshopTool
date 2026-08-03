"""Google AI Lab (Phase 4) and collaborative prioritization (Phase 6).

The lab is entirely non-agent by design: participants use the real Google
surfaces signed in as themselves, and the platform holds the exercise, the deep
link, and their reflection. No prompt is ever proxied through Tilicho
credentials — Technical PRD §10.

Scoring is collaborative: AI pre-fills, participants score, the facilitator can
override. All three are rows in `scores` distinguished by `source`, so a ranking
can always be explained.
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
    return {"workshop": workshop, "workspace": workspace, "headers": headers, "base": base}


# --- Google AI Lab ----------------------------------------------------------


def _make_exercise(client: TestClient, ctx, title="Build a meeting summariser") -> dict:
    return client.post(
        f"{ctx['base']}/exercises",
        json={
            "title": title,
            "instructions": "Paste a transcript and ask Gemini for decisions and owners.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
            "suggested_prompt": "Summarise the decisions and owners in this transcript.",
        },
        headers=ctx["headers"],
    ).json()["data"]


def test_facilitator_authors_an_exercise(client: TestClient, ctx) -> None:
    exercise = _make_exercise(client, ctx)

    assert exercise["title"] == "Build a meeting summariser"
    assert exercise["surface"] == "gemini"
    assert exercise["is_active"] is False, "authoring must not publish it to the room"


def test_deep_link_must_be_a_google_surface(client: TestClient, ctx) -> None:
    """The lab points at Google's own products. A link anywhere else is a mistake."""
    response = client.post(
        f"{ctx['base']}/exercises",
        json={
            "title": "Sketchy",
            "instructions": "x",
            "surface": "gemini",
            "deep_link": "https://not-google.example/app",
        },
        headers=ctx["headers"],
    )

    assert response.status_code == 422


def test_participants_only_see_activated_exercises(client: TestClient, ctx) -> None:
    exercise = _make_exercise(client, ctx)
    assert client.get("/api/v1/session/exercises").json()["data"] == []

    client.post(f"{ctx['base']}/exercises/{exercise['id']}/activate", headers=ctx["headers"])

    visible = client.get("/api/v1/session/exercises").json()["data"]
    assert [e["title"] for e in visible] == ["Build a meeting summariser"]


def test_participant_records_a_reflection(client: TestClient, ctx) -> None:
    exercise = _make_exercise(client, ctx)
    client.post(f"{ctx['base']}/exercises/{exercise['id']}/activate", headers=ctx["headers"])

    response = client.post(
        f"/api/v1/session/exercises/{exercise['id']}/reflection",
        json={
            "what_i_tried": "Fed it a board pack",
            "what_i_noticed": "It found three decisions I had missed",
            "where_it_applies": "Monthly ops review",
        },
    )

    assert response.status_code == 201
    assert response.json()["data"]["what_i_noticed"].startswith("It found")


def test_reflection_replaces_rather_than_duplicates(client: TestClient, ctx) -> None:
    exercise = _make_exercise(client, ctx)
    client.post(f"{ctx['base']}/exercises/{exercise['id']}/activate", headers=ctx["headers"])
    url = f"/api/v1/session/exercises/{exercise['id']}/reflection"

    client.post(url, json={"what_i_tried": "first", "what_i_noticed": "a"})
    client.post(url, json={"what_i_tried": "second", "what_i_noticed": "b"})

    submissions = client.get(
        f"{ctx['base']}/exercises/{exercise['id']}/submissions", headers=ctx["headers"]
    ).json()["data"]
    assert len(submissions) == 1
    assert submissions[0]["what_i_tried"] == "second"


def test_facilitator_sees_completion_progress(client: TestClient, ctx) -> None:
    exercise = _make_exercise(client, ctx)
    client.post(f"{ctx['base']}/exercises/{exercise['id']}/activate", headers=ctx["headers"])
    client.post(
        f"/api/v1/session/exercises/{exercise['id']}/reflection",
        json={"what_i_tried": "x", "what_i_noticed": "y"},
    )

    progress = client.get(
        f"{ctx['base']}/exercises/progress", headers=ctx["headers"]
    ).json()["data"]

    assert progress[0]["completed"] == 1
    assert progress[0]["participants"] == 1


def test_cannot_reflect_on_an_inactive_exercise(client: TestClient, ctx) -> None:
    exercise = _make_exercise(client, ctx)

    response = client.post(
        f"/api/v1/session/exercises/{exercise['id']}/reflection",
        json={"what_i_tried": "x", "what_i_noticed": "y"},
    )

    assert response.status_code == 409


# --- prioritization ---------------------------------------------------------

DIMENSIONS = [
    "business_value",
    "strategic_alignment",
    "technical_feasibility",
    "organizational_readiness",
    "risk",
    "expected_impact",
]


def _make_opportunity(client: TestClient, ctx, title="Automate quote generation") -> dict:
    return client.post(
        f"{ctx['base']}/opportunities",
        json={"title": title, "summary": "Quoting takes four days of back-and-forth."},
        headers=ctx["headers"],
    ).json()["data"]


def test_opportunity_starts_unscored(client: TestClient, ctx) -> None:
    opportunity = _make_opportunity(client, ctx)

    assert opportunity["title"] == "Automate quote generation"
    assert opportunity["score"] is None


def test_participant_scores_every_dimension(client: TestClient, ctx) -> None:
    opportunity = _make_opportunity(client, ctx)

    response = client.post(
        f"/api/v1/session/opportunities/{opportunity['id']}/scores",
        json={"scores": {d: 4 for d in DIMENSIONS}},
    )

    assert response.status_code == 200


def test_scores_must_be_within_range(client: TestClient, ctx) -> None:
    opportunity = _make_opportunity(client, ctx)

    response = client.post(
        f"/api/v1/session/opportunities/{opportunity['id']}/scores",
        json={"scores": {**{d: 4 for d in DIMENSIONS}, "risk": 99}},
    )

    assert response.status_code == 422


def test_unknown_dimension_is_rejected(client: TestClient, ctx) -> None:
    opportunity = _make_opportunity(client, ctx)

    response = client.post(
        f"/api/v1/session/opportunities/{opportunity['id']}/scores",
        json={"scores": {**{d: 4 for d in DIMENSIONS}, "vibes": 5}},
    )

    assert response.status_code == 422


def test_rescoring_replaces_the_previous_score(client: TestClient, ctx) -> None:
    opportunity = _make_opportunity(client, ctx)
    url = f"/api/v1/session/opportunities/{opportunity['id']}/scores"

    client.post(url, json={"scores": {d: 2 for d in DIMENSIONS}})
    client.post(url, json={"scores": {d: 5 for d in DIMENSIONS}})

    detail = client.get(
        f"{ctx['base']}/opportunities/{opportunity['id']}", headers=ctx["headers"]
    ).json()["data"]

    assert detail["participant_count"] == 1
    assert detail["score"] == 5.0


def test_facilitator_override_wins_over_participants(client: TestClient, ctx) -> None:
    """A facilitator adjustment must beat the room average, or 'override' means nothing."""
    opportunity = _make_opportunity(client, ctx)
    client.post(
        f"/api/v1/session/opportunities/{opportunity['id']}/scores",
        json={"scores": {d: 2 for d in DIMENSIONS}},
    )

    client.post(
        f"{ctx['base']}/opportunities/{opportunity['id']}/scores",
        json={"scores": {d: 5 for d in DIMENSIONS}},
        headers=ctx["headers"],
    )

    detail = client.get(
        f"{ctx['base']}/opportunities/{opportunity['id']}", headers=ctx["headers"]
    ).json()["data"]
    assert detail["score"] == 5.0
    assert detail["score_source"] == "facilitator"


def test_backlog_is_ranked_by_score(client: TestClient, ctx) -> None:
    low = _make_opportunity(client, ctx, "Low value")
    high = _make_opportunity(client, ctx, "High value")
    for opportunity, value in ((low, 2), (high, 5)):
        client.post(
            f"{ctx['base']}/opportunities/{opportunity['id']}/scores",
            json={"scores": {d: value for d in DIMENSIONS}},
            headers=ctx["headers"],
        )

    ranked = client.get(f"{ctx['base']}/opportunities", headers=ctx["headers"]).json()["data"]

    assert [o["title"] for o in ranked] == ["High value", "Low value"]


def test_opportunities_are_tenant_scoped(client: TestClient, ctx, make_workspace) -> None:
    _make_opportunity(client, ctx)
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(f"{ctx['base']}/opportunities", headers={"X-Dev-User": intruder.email})

    assert response.status_code == 404


# --- editing a lab while the room is in it ----------------------------------


def test_the_organizer_can_correct_an_exercise_mid_session(client: TestClient, ctx) -> None:
    """Spec 6.5: AI Labs are updatable live from within the website. A typo in
    a prompt in front of forty people needed a fix, not a second exercise."""
    exercise = _make_exercise(client, ctx)

    response = client.put(
        f"{ctx['base']}/exercises/{exercise['id']}",
        json={
            "title": "Summarise a real supplier contract",
            "instructions": "Paste a contract you actually own.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
            "suggested_prompt": "Summarise the obligations in plain English.",
        },
        headers=ctx["headers"],
    )

    assert response.status_code == 200
    assert response.json()["data"]["title"] == "Summarise a real supplier contract"


def test_an_edited_exercise_keeps_the_reflections_already_written(
    client: TestClient, ctx
) -> None:
    """Replacing it with a new one would throw away everyone's work."""
    exercise = _make_exercise(client, ctx)
    client.post(f"{ctx['base']}/exercises/{exercise['id']}/activate", headers=ctx["headers"])
    client.post(
        f"/api/v1/session/exercises/{exercise['id']}/reflection",
        json={"what_i_tried": "Pasted a contract", "what_i_noticed": "It missed the dates"},
    )

    client.put(
        f"{ctx['base']}/exercises/{exercise['id']}",
        json={
            "title": "Corrected",
            "instructions": "Corrected instructions.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
        headers=ctx["headers"],
    )

    kept = client.get(
        f"{ctx['base']}/exercises/{exercise['id']}/submissions", headers=ctx["headers"]
    ).json()["data"]
    assert len(kept) == 1


def test_editing_an_exercise_tells_the_room(client: TestClient, ctx) -> None:
    """People have the lab open. A silent change is a change nobody sees."""
    exercise = _make_exercise(client, ctx)

    client.put(
        f"{ctx['base']}/exercises/{exercise['id']}",
        json={
            "title": "Corrected",
            "instructions": "Corrected instructions.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
        headers=ctx["headers"],
    )

    events = client.get(f"{ctx['base']}/events", headers=ctx["headers"]).json()["data"]
    assert any(e["kind"] == "exercise.updated" for e in events["events"])


def test_an_edit_cannot_point_the_lab_off_google(client: TestClient, ctx) -> None:
    """The same trust boundary as creation — otherwise editing is the way round it."""
    exercise = _make_exercise(client, ctx)

    response = client.put(
        f"{ctx['base']}/exercises/{exercise['id']}",
        json={
            "title": "Elsewhere",
            "instructions": "Go here instead.",
            "surface": "gemini",
            "deep_link": "https://evil.example.com/steal",
        },
        headers=ctx["headers"],
    )

    assert response.status_code == 422


def test_an_exercise_from_another_workshop_cannot_be_edited(
    client: TestClient, ctx, make_workspace
) -> None:
    exercise = _make_exercise(client, ctx)
    _, other_user = make_workspace("Rival", "rival@tilicho.in")

    response = client.put(
        f"{ctx['base']}/exercises/{exercise['id']}",
        json={
            "title": "Mine now",
            "instructions": "x",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
        headers={"X-Dev-User": other_user.email},
    )

    assert response.status_code == 404
