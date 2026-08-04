"""The participant path: join by code, then submit pain points.

Participant identity is a signed cookie scoped to one workshop. Email is
self-asserted and is NOT a security boundary — it exists for re-identification
across devices and for attribution by department.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(name="live_workshop")
def live_workshop_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    headers = {"X-Dev-User": user.email}
    created = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers=headers,
    )
    workshop = created.json()["data"]
    client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}/live",
        headers=headers,
    )
    return workshop, workspace, headers


def test_join_with_a_valid_code_sets_a_participant_session(
    client: TestClient, live_workshop
) -> None:
    workshop, _, _ = live_workshop

    response = client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "Dana"
    assert data["workshop_id"] == workshop["id"]
    # Host-only by rule: the __Host- prefix forces Secure, Path=/ and no Domain.
    assert any(c.startswith("__Host-") for c in response.cookies.keys())


def test_join_with_an_unknown_code_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/join",
        json={"join_code": "ZZZZZZ", "name": "Dana", "email": "dana@acme.com"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_rejoining_with_the_same_email_returns_the_same_participant(
    client: TestClient, live_workshop
) -> None:
    workshop, _, _ = live_workshop
    payload = {"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"}

    first = client.post("/api/v1/join", json=payload)
    second = client.post("/api/v1/join", json=payload)

    assert first.json()["data"]["id"] == second.json()["data"]["id"]


def test_participant_can_submit_a_pain_point(client: TestClient, live_workshop) -> None:
    workshop, _, _ = live_workshop
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )

    response = client.post(
        "/api/v1/pain-points",
        json={"text": "Month-end close takes nine days", "category": "manual_process"},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["text"] == "Month-end close takes nine days"
    assert data["category"] == "manual_process"
    assert data["source"] == "floating"


def test_pain_point_category_must_be_known(client: TestClient, live_workshop) -> None:
    workshop, _, _ = live_workshop
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )

    response = client.post(
        "/api/v1/pain-points",
        json={"text": "Something", "category": "not_a_real_category"},
    )

    assert response.status_code == 422


def test_submitting_without_joining_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/pain-points",
        json={"text": "Anonymous complaint", "category": "pain_point"},
    )

    assert response.status_code == 401


def test_facilitator_sees_pain_points_for_their_workshop(
    client: TestClient, live_workshop
) -> None:
    workshop, workspace, headers = live_workshop
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )
    client.post(
        "/api/v1/pain-points",
        json={"text": "Month-end close takes nine days", "category": "manual_process"},
    )

    response = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}/pain-points",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()["data"]) == 1


def test_participant_sees_the_enabled_document(client: TestClient, live_workshop) -> None:
    workshop, workspace, headers = live_workshop
    url = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}/versions"
    version = client.post(
        url, json={"html": "<h1>Live</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]
    client.post(f"{url}/{version['id']}/enable", headers=headers)
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )

    response = client.get("/api/v1/session/document")

    assert response.status_code == 200
    assert response.json()["data"]["html"] == "<h1>Live</h1>"


def test_participant_gets_404_before_anything_is_enabled(
    client: TestClient, live_workshop
) -> None:
    workshop, _, _ = live_workshop
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )

    response = client.get("/api/v1/session/document")

    assert response.status_code == 404
