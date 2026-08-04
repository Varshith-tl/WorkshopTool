"""The content host — Technical PRD §3.2.

Generated documents are served from a different host than the application, and
that host has no session auth at all. It cannot: a cookie readable there is a
cookie the sandbox story assumes does not exist.

So the capability travels in the URL. The app mints a short-lived HMAC token for
a version; the content host verifies it and serves the document. No cookie, no
membership lookup, no way to enumerate other tenants' documents.
"""

import pytest
from fastapi.testclient import TestClient

from app.content import create_content_app

SDK = "<!-- workshop-sdk -->"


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
    version = client.post(
        f"{base}/versions",
        json={"html": f"{SDK}<h1>Acme</h1>", "kind": "primary"},
        headers=headers,
    ).json()["data"]
    return {"workspace": workspace, "headers": headers, "base": base, "version": version}


@pytest.fixture(name="content")
def content_fixture(session):  # type: ignore[no-untyped-def]
    """The content host as its own app — it really is a separate service."""
    from app.db import get_session

    app = create_content_app()

    def override():  # FastAPI expects a generator here, as get_session is one.
        yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as content_client:
        yield content_client


# --- minting the capability -------------------------------------------------


def test_the_app_mints_a_signed_content_url(client: TestClient, ctx) -> None:
    response = client.get(
        f"{ctx['base']}/versions/{ctx['version']['id']}/content-url", headers=ctx["headers"]
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["url"].startswith("http")
    assert ctx["version"]["id"] in data["url"]
    assert "token=" in data["url"]
    assert data["expires_in"] > 0


def test_minting_is_tenant_scoped(client: TestClient, ctx, make_workspace) -> None:
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(
        f"{ctx['base']}/versions/{ctx['version']['id']}/content-url",
        headers={"X-Dev-User": intruder.email},
    )

    assert response.status_code == 404


# --- serving the document ---------------------------------------------------


def _token(client: TestClient, ctx) -> str:
    url = client.get(
        f"{ctx['base']}/versions/{ctx['version']['id']}/content-url", headers=ctx["headers"]
    ).json()["data"]["url"]
    return url.split("token=")[1]


def test_the_content_host_serves_the_document(client: TestClient, ctx, content) -> None:
    token = _token(client, ctx)

    response = content.get(f"/v/{ctx['version']['id']}?token={token}")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<h1>Acme</h1>" in response.text


def test_the_document_carries_the_restrictive_csp(client: TestClient, ctx, content) -> None:
    token = _token(client, ctx)

    response = content.get(f"/v/{ctx['version']['id']}?token={token}")
    csp = response.headers["content-security-policy"]

    # The load-bearing directive: AI-authored JavaScript cannot make ANY request.
    assert "connect-src 'none'" in csp
    assert "default-src 'none'" in csp
    assert "form-action 'none'" in csp
    assert response.headers["x-content-type-options"] == "nosniff"


def test_the_host_sdk_is_injected_by_the_server(client: TestClient, ctx, content) -> None:
    """The document does not have to remember to include it — the host does it."""
    token = _token(client, ctx)

    response = content.get(f"/v/{ctx['version']['id']}?token={token}")

    assert "window.workshop" in response.text
    assert "postMessage" in response.text


def test_a_missing_token_is_refused(ctx, content) -> None:
    assert content.get(f"/v/{ctx['version']['id']}").status_code == 403


def test_a_forged_token_is_refused(ctx, content) -> None:
    response = content.get(f"/v/{ctx['version']['id']}?token=not-a-real-token")

    assert response.status_code == 403


def test_a_token_for_one_version_does_not_open_another(
    client: TestClient, ctx, content
) -> None:
    """The capability is per document, or it is not a capability."""
    other = client.post(
        f"{ctx['base']}/versions",
        json={"html": f"{SDK}<h1>Other</h1>", "kind": "primary"},
        headers=ctx["headers"],
    ).json()["data"]
    token = _token(client, ctx)

    response = content.get(f"/v/{other['id']}?token={token}")

    assert response.status_code == 403


def test_an_expired_token_is_refused(client: TestClient, ctx, content) -> None:
    from app.services.content_tokens import sign_content_token

    expired = sign_content_token(ctx["version"]["id"], ttl_seconds=-1)

    response = content.get(f"/v/{ctx['version']['id']}?token={expired}")

    assert response.status_code == 403


def test_an_unknown_version_is_not_found(content) -> None:
    from app.services.content_tokens import sign_content_token

    missing = "00000000-0000-0000-0000-000000000000"
    response = content.get(f"/v/{missing}?token={sign_content_token(missing)}")

    assert response.status_code == 404


def test_the_content_host_has_no_other_routes(content) -> None:
    """It serves documents. Anything else here would be a way in."""
    paths = {route.path for route in content.app.routes if hasattr(route, "path")}

    assert paths <= {"/v/{version_id}", "/health"} | {
        "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"
    }


def test_participants_get_a_content_url_not_raw_html(client: TestClient, ctx) -> None:
    """Participants render from the content host too — same origin story."""
    headers, base = ctx["headers"], ctx["base"]
    client.post(f"{base}/versions/{ctx['version']['id']}/enable", headers=headers)
    client.post(f"{base}/live", headers=headers)
    workshop = client.get(base, headers=headers).json()["data"]
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )

    response = client.get("/api/v1/session/content-url")

    assert response.status_code == 200
    data = response.json()["data"]
    assert "token=" in data["url"]
    assert data["has_next"] is False


def test_a_participant_content_url_needs_a_session(client: TestClient) -> None:
    assert client.get("/api/v1/session/content-url").status_code == 401
