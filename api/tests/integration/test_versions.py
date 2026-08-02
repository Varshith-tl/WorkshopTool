"""Workshop versions are immutable; enabling is what makes one live.

This is the model that gives undo, rollback, and the two-website flow for free,
so it is worth pinning down before any agent exists to produce versions.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(name="workshop")
def workshop_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    headers = {"X-Dev-User": user.email}
    created = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers=headers,
    )
    return created.json()["data"], workspace, headers


def _versions_url(workspace_id: str, workshop_id: str) -> str:
    return f"/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}/versions"


def test_creating_a_version_assigns_the_next_ordinal(client: TestClient, workshop) -> None:
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])

    first = client.post(url, json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers)
    second = client.post(url, json={"html": "<h1>Two</h1>", "kind": "primary"}, headers=headers)

    assert first.json()["data"]["ordinal"] == 1
    assert second.json()["data"]["ordinal"] == 2


def test_a_version_after_the_first_is_not_enabled(client: TestClient, workshop) -> None:
    """The first version publishes itself; everything after it waits.

    An edit made during a live session must not swap the document out from
    under the room. See tests/integration/test_publishing.py for why the first
    one is the exception.
    """
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])
    client.post(url, json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers)

    response = client.post(url, json={"html": "<h1>Two</h1>", "kind": "primary"}, headers=headers)

    assert response.json()["data"]["enabled_at"] is None


def test_enabling_a_version_makes_it_the_live_one(client: TestClient, workshop) -> None:
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])
    created = client.post(
        url, json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]

    enabled = client.post(f"{url}/{created['id']}/enable", headers=headers)

    assert enabled.status_code == 200
    assert enabled.json()["data"]["enabled_at"] is not None


def test_rollback_re_enables_an_earlier_version(client: TestClient, workshop) -> None:
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])
    v1 = client.post(
        url, json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]
    v2 = client.post(
        url, json={"html": "<h1>Two</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]

    client.post(f"{url}/{v1['id']}/enable", headers=headers)
    client.post(f"{url}/{v2['id']}/enable", headers=headers)
    client.post(f"{url}/{v1['id']}/enable", headers=headers)

    live = client.get(f"{url}/live", headers=headers)
    assert live.json()["data"]["id"] == v1["id"]
    assert live.json()["data"]["ordinal"] == 1


def test_versions_are_immutable(client: TestClient, workshop) -> None:
    """There is deliberately no update endpoint. Editing produces a new version."""
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])
    created = client.post(
        url, json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]

    response = client.patch(
        f"{url}/{created['id']}", json={"html": "<h1>Edited</h1>"}, headers=headers
    )

    assert response.status_code == 405


def test_generated_html_with_an_external_script_is_rejected(
    client: TestClient, workshop
) -> None:
    """Validation from the Technical PRD §3.6 — enforced at the boundary, not in the agent."""
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])

    response = client.post(
        url,
        json={"html": '<h1>Hi</h1><script src="https://evil.example/x.js"></script>'},
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_version_html_is_retrievable_for_rendering(client: TestClient, workshop) -> None:
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])
    created = client.post(
        url, json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]

    response = client.get(f"{url}/{created['id']}/html", headers=headers)

    assert response.status_code == 200
    assert response.json()["data"]["html"] == "<h1>One</h1>"


def test_version_html_is_tenant_scoped(client: TestClient, workshop, make_workspace) -> None:
    ws, workspace, headers = workshop
    url = _versions_url(str(workspace.id), ws["id"])
    created = client.post(
        url, json={"html": "<h1>One</h1>", "kind": "primary"}, headers=headers
    ).json()["data"]
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(f"{url}/{created['id']}/html", headers={"X-Dev-User": intruder.email})

    assert response.status_code == 404
