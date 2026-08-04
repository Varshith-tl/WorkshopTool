"""The tenancy guard.

This is the test that makes "multi-tenant with complete isolation" defensible.
Every tenant-owned resource added to the API adds a case here.

Cross-workspace reads return 404, never 403 — the existence of a resource is
itself tenant information.
"""

from fastapi.testclient import TestClient


def test_cannot_read_another_workspace(client: TestClient, make_workspace) -> None:
    acme, acme_user = make_workspace("Acme", "acme@tilicho.in")
    _, globex_user = make_workspace("Globex", "globex@tilicho.in")

    mine = client.get(
        f"/api/v1/workspaces/{acme.id}", headers={"X-Dev-User": acme_user.email}
    )
    theirs = client.get(
        f"/api/v1/workspaces/{acme.id}", headers={"X-Dev-User": globex_user.email}
    )

    assert mine.status_code == 200
    assert theirs.status_code == 404, "cross-workspace read must 404, not 403"


def test_workspace_list_only_shows_own_workspaces(client: TestClient, make_workspace) -> None:
    make_workspace("Acme", "acme@tilicho.in")
    _, globex_user = make_workspace("Globex", "globex@tilicho.in")

    response = client.get("/api/v1/workspaces", headers={"X-Dev-User": globex_user.email})

    names = [w["name"] for w in response.json()["data"]]
    assert names == ["Globex"]


def test_cannot_list_workshops_in_another_workspace(client: TestClient, make_workspace) -> None:
    acme, acme_user = make_workspace("Acme", "acme@tilicho.in")
    _, globex_user = make_workspace("Globex", "globex@tilicho.in")

    client.post(
        f"/api/v1/workspaces/{acme.id}/workshops",
        json={"title": "Acme AI Day"},
        headers={"X-Dev-User": acme_user.email},
    )

    response = client.get(
        f"/api/v1/workspaces/{acme.id}/workshops",
        headers={"X-Dev-User": globex_user.email},
    )

    assert response.status_code == 404


def test_cannot_read_a_workshop_through_your_own_workspace(
    client: TestClient, make_workspace
) -> None:
    """Guards against resolving a workshop by id without re-checking the tenant."""
    acme, acme_user = make_workspace("Acme", "acme@tilicho.in")
    globex, globex_user = make_workspace("Globex", "globex@tilicho.in")

    created = client.post(
        f"/api/v1/workspaces/{acme.id}/workshops",
        json={"title": "Acme AI Day"},
        headers={"X-Dev-User": acme_user.email},
    )
    workshop_id = created.json()["data"]["id"]

    response = client.get(
        f"/api/v1/workspaces/{globex.id}/workshops/{workshop_id}",
        headers={"X-Dev-User": globex_user.email},
    )

    assert response.status_code == 404
