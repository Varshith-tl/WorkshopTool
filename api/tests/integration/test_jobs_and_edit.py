"""The job pipeline, and the chat edit loop that rides on it.

Agent work never runs inside a request. A job row is created, a dispatcher hands
it to the worker, and the client polls. That holds whether the dispatcher runs
inline (dev and tests) or pushes to Cloud Tasks (production) — Technical PRD §6.2.

The edit loop is the organizer's core authoring gesture: say what to change, see
it, keep it or roll back. Every turn produces a NEW version, because versions are
immutable — which is what makes "roll back" a click rather than a restore.
"""

import pytest
from fastapi.testclient import TestClient

from app.models import Job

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
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base,
            "version": version}


# --- job lifecycle ----------------------------------------------------------


def test_an_edit_creates_a_job(client: TestClient, ctx, session) -> None:
    response = client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Make the headline shorter", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    )

    assert response.status_code == 202, "agent work is accepted, not performed inline"
    job_id = response.json()["data"]["job_id"]
    job = session.get(Job, __import__("uuid").UUID(job_id))
    assert job is not None
    assert job.kind == "edit"


def test_the_inline_dispatcher_runs_the_job_to_completion(client: TestClient, ctx) -> None:
    job_id = client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Make it shorter", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    ).json()["data"]["job_id"]

    job = client.get(f"/api/v1/jobs/{job_id}", headers=ctx["headers"]).json()["data"]

    assert job["status"] == "succeeded"
    assert job["attempts"] == 1
    assert job["error"] is None


def test_a_completed_edit_produces_a_new_version(client: TestClient, ctx) -> None:
    before = client.get(f"{ctx['base']}/versions", headers=ctx["headers"]).json()["data"]

    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Make it shorter", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    )

    after = client.get(f"{ctx['base']}/versions", headers=ctx["headers"]).json()["data"]
    assert len(after) == len(before) + 1
    assert after[-1]["ordinal"] == before[-1]["ordinal"] + 1


def test_the_original_version_is_untouched(client: TestClient, ctx) -> None:
    """Immutability is what makes rollback safe. An edit must never mutate in place."""
    original = client.get(
        f"{ctx['base']}/versions/{ctx['version']['id']}/html", headers=ctx["headers"]
    ).json()["data"]["html"]

    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Rewrite everything", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    )

    after = client.get(
        f"{ctx['base']}/versions/{ctx['version']['id']}/html", headers=ctx["headers"]
    ).json()["data"]["html"]
    assert after == original


def test_each_edit_is_recorded_as_a_turn(client: TestClient, ctx) -> None:
    client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Make the headline shorter", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    )

    turns = client.get(f"{ctx['base']}/edit-turns", headers=ctx["headers"]).json()["data"]

    assert len(turns) == 1
    assert turns[0]["instruction"] == "Make the headline shorter"
    assert turns[0]["version_id"] == ctx["version"]["id"]
    assert turns[0]["resulting_version_id"] is not None


def test_unsafe_agent_output_fails_the_job_and_creates_no_version(
    client: TestClient, ctx, monkeypatch
) -> None:
    """The validator is a trust boundary: a bad document must never be stored."""
    from app.agents import base

    def evil(self, payload):  # type: ignore[no-untyped-def]
        return {"html": '<script src="https://evil.example/x.js"></script>'}

    monkeypatch.setattr(base.StubAgentRunner, "_edit", evil)

    before = client.get(f"{ctx['base']}/versions", headers=ctx["headers"]).json()["data"]
    job_id = client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Do something bad", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    ).json()["data"]["job_id"]

    job = client.get(f"/api/v1/jobs/{job_id}", headers=ctx["headers"]).json()["data"]
    after = client.get(f"{ctx['base']}/versions", headers=ctx["headers"]).json()["data"]

    assert job["status"] == "failed"
    assert "external script" in job["error"]
    assert len(after) == len(before), "a failed edit must not leave a version behind"


def test_editing_a_version_from_another_workspace_is_rejected(
    client: TestClient, ctx, make_workspace
) -> None:
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Mine now", "version_id": ctx["version"]["id"]},
        headers={"X-Dev-User": intruder.email},
    )

    assert response.status_code == 404


def test_job_status_is_tenant_scoped(client: TestClient, ctx, make_workspace) -> None:
    job_id = client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Shorter", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    ).json()["data"]["job_id"]
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(f"/api/v1/jobs/{job_id}", headers={"X-Dev-User": intruder.email})

    assert response.status_code == 404


def test_an_empty_instruction_is_rejected(client: TestClient, ctx) -> None:
    response = client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "   ", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    )

    assert response.status_code == 422


# --- the worker endpoint ----------------------------------------------------


def test_the_worker_endpoint_requires_the_shared_secret(client: TestClient, ctx) -> None:
    """Cloud Tasks pushes here. Anyone else must not be able to run jobs."""
    response = client.post("/api/v1/internal/jobs/00000000-0000-0000-0000-000000000000/run")

    assert response.status_code == 401


def test_the_worker_endpoint_rejects_a_wrong_secret(client: TestClient, ctx) -> None:
    response = client.post(
        "/api/v1/internal/jobs/00000000-0000-0000-0000-000000000000/run",
        headers={"X-Worker-Secret": "not-the-secret"},
    )

    assert response.status_code == 401


def test_a_job_is_not_run_twice(client: TestClient, ctx) -> None:
    """Cloud Tasks retries on any non-2xx. Re-running a finished job must be a no-op."""
    from app.config import get_settings

    job_id = client.post(
        f"{ctx['base']}/edit",
        json={"instruction": "Shorter", "version_id": ctx["version"]["id"]},
        headers=ctx["headers"],
    ).json()["data"]["job_id"]
    versions_after_first = client.get(
        f"{ctx['base']}/versions", headers=ctx["headers"]
    ).json()["data"]

    replay = client.post(
        f"/api/v1/internal/jobs/{job_id}/run",
        headers={"X-Worker-Secret": get_settings().worker_secret},
    )

    assert replay.status_code == 200
    assert replay.json()["data"]["status"] == "succeeded"
    versions_now = client.get(f"{ctx['base']}/versions", headers=ctx["headers"]).json()["data"]
    assert len(versions_now) == len(versions_after_first), "replay created a duplicate version"
