"""Workshops: creation, join codes, and the workshop lifecycle."""

from fastapi.testclient import TestClient


def test_create_workshop_generates_a_join_code(client: TestClient, make_workspace) -> None:
    workspace, user = make_workspace("Acme", "acme@tilicho.in")

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day", "scheduled_at": "2026-09-01T09:00:00Z"},
        headers={"X-Dev-User": user.email},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["title"] == "Acme AI Day"
    assert data["status"] == "draft"
    assert len(data["join_code"]) == 6
    assert data["join_code"].isupper()


def test_join_codes_are_unique(client: TestClient, make_workspace) -> None:
    workspace, user = make_workspace("Acme", "acme@tilicho.in")

    codes = set()
    for i in range(10):
        response = client.post(
            f"/api/v1/workspaces/{workspace.id}/workshops",
            json={"title": f"Workshop {i}"},
            headers={"X-Dev-User": user.email},
        )
        codes.add(response.json()["data"]["join_code"])

    assert len(codes) == 10


def test_workshop_must_be_live_before_participants_can_join(
    client: TestClient, make_workspace
) -> None:
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    created = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers={"X-Dev-User": user.email},
    )
    join_code = created.json()["data"]["join_code"]

    response = client.post(
        "/api/v1/join",
        json={"join_code": join_code, "name": "Dana", "email": "dana@acme.com"},
    )

    assert response.status_code == 409
    # "not open" rather than "not live": a launched workshop outside its
    # scheduled slot is refused too. See tests/integration/test_admission.py.
    assert response.json()["error"]["code"] == "workshop_not_open"


def test_facilitator_can_take_a_workshop_live(client: TestClient, make_workspace) -> None:
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    created = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers={"X-Dev-User": user.email},
    )
    workshop_id = created.json()["data"]["id"]

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops/{workshop_id}/live",
        headers={"X-Dev-User": user.email},
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "live"
