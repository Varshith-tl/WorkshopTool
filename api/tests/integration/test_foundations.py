"""Phase 0/1: invitations, scheduling, documents, and editable research.

The research agent does not exist yet. What exists is the shell it fills:
documents get uploaded and their text extracted (no AI involved), and every
research field carries provenance so a consultant can correct the AI without
destroying what it originally said — Technical PRD §5.2.
"""

import io

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(name="ws")
def ws_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    return workspace, {"X-Dev-User": user.email}


# --- invitations ------------------------------------------------------------


def test_admin_invites_a_facilitator(client: TestClient, ws) -> None:
    workspace, headers = ws

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/invitations",
        json={"email": "new@tilicho.in", "role": "facilitator"},
        headers=headers,
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["email"] == "new@tilicho.in"
    assert data["accepted_at"] is None
    # The raw token is returned exactly once, so it can be put in a link.
    assert len(data["token"]) > 20


def test_invitation_token_is_not_readable_afterwards(client: TestClient, ws) -> None:
    workspace, headers = ws
    client.post(
        f"/api/v1/workspaces/{workspace.id}/invitations",
        json={"email": "new@tilicho.in", "role": "facilitator"},
        headers=headers,
    )

    listed = client.get(f"/api/v1/workspaces/{workspace.id}/invitations", headers=headers)

    assert "token" not in listed.json()["data"][0], "only the hash is stored"


def test_accepting_an_invitation_creates_the_membership(client: TestClient, ws) -> None:
    workspace, headers = ws
    token = client.post(
        f"/api/v1/workspaces/{workspace.id}/invitations",
        json={"email": "new@tilicho.in", "role": "facilitator"},
        headers=headers,
    ).json()["data"]["token"]

    accepted = client.post(
        "/api/v1/invitations/accept",
        json={"token": token, "name": "New Person"},
    )

    assert accepted.status_code == 200
    # The invitee can now see the workspace.
    theirs = client.get("/api/v1/workspaces", headers={"X-Dev-User": "new@tilicho.in"})
    assert [w["name"] for w in theirs.json()["data"]] == ["Acme"]


def test_an_invitation_cannot_be_used_twice(client: TestClient, ws) -> None:
    workspace, headers = ws
    token = client.post(
        f"/api/v1/workspaces/{workspace.id}/invitations",
        json={"email": "new@tilicho.in", "role": "facilitator"},
        headers=headers,
    ).json()["data"]["token"]
    client.post("/api/v1/invitations/accept", json={"token": token, "name": "New Person"})

    second = client.post(
        "/api/v1/invitations/accept", json={"token": token, "name": "Impostor"}
    )

    assert second.status_code == 409


def test_a_revoked_invitation_cannot_be_accepted(client: TestClient, ws) -> None:
    workspace, headers = ws
    created = client.post(
        f"/api/v1/workspaces/{workspace.id}/invitations",
        json={"email": "new@tilicho.in", "role": "facilitator"},
        headers=headers,
    ).json()["data"]
    client.post(
        f"/api/v1/workspaces/{workspace.id}/invitations/{created['id']}/revoke", headers=headers
    )

    response = client.post(
        "/api/v1/invitations/accept", json={"token": created["token"], "name": "X"}
    )

    assert response.status_code == 409


def test_an_unknown_token_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/invitations/accept", json={"token": "not-a-real-token", "name": "X"}
    )

    assert response.status_code == 404


# --- scheduling -------------------------------------------------------------


def test_workshop_schedule_can_be_set_and_read(client: TestClient, ws) -> None:
    workspace, headers = ws
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={
            "title": "Acme AI Day",
            "scheduled_at": "2026-09-01T09:00:00Z",
            "duration_minutes": 180,
        },
        headers=headers,
    ).json()["data"]

    assert workshop["duration_minutes"] == 180
    assert workshop["scheduled_at"].startswith("2026-09-01")


def test_closing_a_workshop_sets_the_access_window(client: TestClient, ws) -> None:
    """PRD 7.4: participants keep access for a configurable period after the session."""
    workspace, headers = ws
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers=headers,
    ).json()["data"]
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"

    response = client.post(f"{base}/close", json={"access_days": 30}, headers=headers)

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "closed"
    assert response.json()["data"]["access_expires_at"] is not None


# --- documents --------------------------------------------------------------


def test_uploading_a_text_document_extracts_its_text(client: TestClient, ws) -> None:
    workspace, headers = ws

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/documents",
        files={"file": ("brief.txt", io.BytesIO(b"Acme runs 40 plants."), "text/plain")},
        headers=headers,
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["filename"] == "brief.txt"
    assert data["extraction_status"] == "extracted"
    assert "40 plants" in data["extracted_text"]


def test_rejects_an_unsupported_file_type(client: TestClient, ws) -> None:
    workspace, headers = ws

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/documents",
        files={"file": ("virus.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
        headers=headers,
    )

    assert response.status_code == 422


def test_documents_are_tenant_scoped(client: TestClient, ws, make_workspace) -> None:
    workspace, headers = ws
    client.post(
        f"/api/v1/workspaces/{workspace.id}/documents",
        files={"file": ("brief.txt", io.BytesIO(b"secret"), "text/plain")},
        headers=headers,
    )
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(
        f"/api/v1/workspaces/{workspace.id}/documents",
        headers={"X-Dev-User": intruder.email},
    )

    assert response.status_code == 404


# --- research fields with provenance ---------------------------------------


def test_research_fields_start_as_ai_and_can_be_corrected(client: TestClient, ws) -> None:
    workspace, headers = ws
    base = f"/api/v1/workspaces/{workspace.id}/research"

    # Stands in for the research agent's output landing.
    client.post(
        base,
        json={"fields": {"company_overview": "Acme makes widgets.", "industry": "Manufacturing"}},
        headers=headers,
    )

    fields = client.get(base, headers=headers).json()["data"]
    assert {f["path"]: f["source"] for f in fields} == {
        "company_overview": "ai",
        "industry": "ai",
    }

    client.put(
        f"{base}/company_overview",
        json={"value": "Acme makes industrial pumps, not widgets."},
        headers=headers,
    )

    updated = {f["path"]: f for f in client.get(base, headers=headers).json()["data"]}
    assert updated["company_overview"]["source"] == "human"
    assert updated["company_overview"]["value"].startswith("Acme makes industrial pumps")
    assert updated["industry"]["source"] == "ai", "editing one field must not touch another"


def test_the_original_ai_answer_survives_an_edit(client: TestClient, ws) -> None:
    """'What did the AI actually say?' must stay answerable — Technical PRD §5.2."""
    workspace, headers = ws
    base = f"/api/v1/workspaces/{workspace.id}/research"
    client.post(base, json={"fields": {"company_overview": "Original AI text."}}, headers=headers)

    client.put(f"{base}/company_overview", json={"value": "Corrected."}, headers=headers)

    run = client.get(f"{base}/run", headers=headers).json()["data"]
    assert run["output"]["company_overview"] == "Original AI text."


def test_a_field_can_be_reverted_to_the_ai_answer(client: TestClient, ws) -> None:
    workspace, headers = ws
    base = f"/api/v1/workspaces/{workspace.id}/research"
    client.post(base, json={"fields": {"company_overview": "Original AI text."}}, headers=headers)
    client.put(f"{base}/company_overview", json={"value": "Corrected."}, headers=headers)

    client.post(f"{base}/company_overview/revert", headers=headers)

    fields = {f["path"]: f for f in client.get(base, headers=headers).json()["data"]}
    assert fields["company_overview"]["value"] == "Original AI text."
    assert fields["company_overview"]["source"] == "ai"
