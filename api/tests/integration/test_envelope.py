"""Every response uses the { success, data, error } envelope — success and failure alike."""

from fastapi.testclient import TestClient


def test_success_response_is_enveloped(client: TestClient, make_workspace) -> None:
    _, user = make_workspace("Acme", "facilitator@tilicho.in")

    response = client.get("/api/v1/workspaces", headers={"X-Dev-User": user.email})

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["error"] is None
    assert isinstance(body["data"], list)


def test_not_found_is_enveloped_with_error_code(client: TestClient, make_workspace) -> None:
    _, user = make_workspace("Acme", "facilitator@tilicho.in")

    response = client.get(
        "/api/v1/workspaces/00000000-0000-0000-0000-000000000000",
        headers={"X-Dev-User": user.email},
    )

    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "not_found"
    assert isinstance(body["error"]["message"], str)


def test_validation_error_is_enveloped(client: TestClient, make_workspace) -> None:
    _, user = make_workspace("Acme", "facilitator@tilicho.in")

    response = client.post(
        "/api/v1/workspaces", json={}, headers={"X-Dev-User": user.email}
    )

    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "validation_error"


def test_unauthenticated_request_is_enveloped(client: TestClient) -> None:
    response = client.get("/api/v1/workspaces")

    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "unauthenticated"
