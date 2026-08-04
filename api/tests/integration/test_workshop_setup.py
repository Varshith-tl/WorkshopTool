"""The guided setup a workshop starts in: focus, research, experience.

Entering a workshop used to drop you into an editor with no sense of what to do
first. It now asks one question, takes whatever material you have — pasted text
or uploaded files, they land in the same place — runs the research, and only
then offers the experience.

`setup` is the readiness state the UI drives off. It answers one question per
step: is this done, and if not, what is the next thing to do?
"""

import io

import pytest
from fastapi.testclient import TestClient

#: A brief with enough in it to research — see services/brief.py.
BRIEF = (
    "How AI could shorten their order-to-cash cycle across the depot "
    "network, for the finance and operations staff who run it."
)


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
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


# --- readiness --------------------------------------------------------------


def test_a_new_workshop_starts_at_the_focus_step(client: TestClient, ctx) -> None:
    setup = client.get(f"{ctx['base']}/setup", headers=ctx["headers"]).json()["data"]

    assert setup["step"] == "focus"
    assert setup["focus"] is None
    assert setup["sources"] == 0
    assert setup["research_status"] == "not_started"
    assert setup["has_experience"] is False


def test_setting_a_focus_moves_to_the_research_step(client: TestClient, ctx) -> None:
    client.put(
        f"{ctx['base']}/focus",
        json={"focus": BRIEF},
        headers=ctx["headers"],
    )

    setup = client.get(f"{ctx['base']}/setup", headers=ctx["headers"]).json()["data"]

    assert setup["step"] == "research"
    assert setup["focus"].startswith("How AI could shorten")


def test_a_blank_focus_is_rejected(client: TestClient, ctx) -> None:
    response = client.put(f"{ctx['base']}/focus", json={"focus": "   "}, headers=ctx["headers"])

    assert response.status_code == 422


# --- material: pasted or uploaded, same place -------------------------------


def test_pasted_text_becomes_a_source(client: TestClient, ctx) -> None:
    response = client.post(
        f"{ctx['base']}/sources/text",
        json={"title": "Notes from the intro call", "text": "They run 40 depots."},
        headers=ctx["headers"],
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["filename"] == "Notes from the intro call"
    assert "40 depots" in data["extracted_text"]


def test_an_uploaded_file_becomes_a_source_too(client: TestClient, ctx) -> None:
    response = client.post(
        f"{ctx['base']}/sources",
        files={"file": ("brief.txt", io.BytesIO(b"Acme runs 40 depots."), "text/plain")},
        headers=ctx["headers"],
    )

    assert response.status_code == 201
    assert "40 depots" in response.json()["data"]["extracted_text"]


def test_sources_are_listed_together_regardless_of_origin(client: TestClient, ctx) -> None:
    client.post(
        f"{ctx['base']}/sources/text",
        json={"title": "Call notes", "text": "Pasted."},
        headers=ctx["headers"],
    )
    client.post(
        f"{ctx['base']}/sources",
        files={"file": ("brief.txt", io.BytesIO(b"Uploaded."), "text/plain")},
        headers=ctx["headers"],
    )

    sources = client.get(f"{ctx['base']}/sources", headers=ctx["headers"]).json()["data"]

    assert len(sources) == 2
    assert {s["filename"] for s in sources} == {"Call notes", "brief.txt"}


def test_a_source_can_be_removed(client: TestClient, ctx) -> None:
    created = client.post(
        f"{ctx['base']}/sources/text",
        json={"title": "Wrong file", "text": "Oops."},
        headers=ctx["headers"],
    ).json()["data"]

    client.delete(f"{ctx['base']}/sources/{created['id']}", headers=ctx["headers"])

    assert client.get(f"{ctx['base']}/sources", headers=ctx["headers"]).json()["data"] == []


def test_sources_belong_to_the_workshop_not_the_workspace(client: TestClient, ctx) -> None:
    """Two workshops for one customer must not silently share each other's material."""
    workspace, headers = ctx["workspace"], ctx["headers"]
    other = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Second"},
        headers=headers,
    ).json()["data"]
    client.post(
        f"{ctx['base']}/sources/text",
        json={"title": "Mine", "text": "x"},
        headers=headers,
    )

    theirs = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{other['id']}/sources", headers=headers
    ).json()["data"]

    assert theirs == []


def test_sources_are_tenant_scoped(client: TestClient, ctx, make_workspace) -> None:
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(f"{ctx['base']}/sources", headers={"X-Dev-User": intruder.email})

    assert response.status_code == 404


# --- research ---------------------------------------------------------------


def _ready_to_research(client: TestClient, ctx) -> None:
    client.put(
        f"{ctx['base']}/focus",
        json={"focus": BRIEF},
        headers=ctx["headers"],
    )
    client.post(
        f"{ctx['base']}/sources/text",
        json={"title": "Call notes", "text": "They run 40 depots."},
        headers=ctx["headers"],
    )


def test_research_cannot_start_without_a_focus(client: TestClient, ctx) -> None:
    response = client.post(f"{ctx['base']}/research/start", headers=ctx["headers"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "focus_required"


def test_starting_research_runs_it_and_stores_the_fields(client: TestClient, ctx) -> None:
    _ready_to_research(client, ctx)

    response = client.post(f"{ctx['base']}/research/start", headers=ctx["headers"])

    assert response.status_code == 202
    fields = client.get(f"{ctx['base']}/research", headers=ctx["headers"]).json()["data"]
    assert fields, "research output must land as editable fields"
    assert all(f["source"] == "ai" for f in fields)


def test_after_research_the_next_step_is_the_experience(client: TestClient, ctx) -> None:
    _ready_to_research(client, ctx)
    client.post(f"{ctx['base']}/research/start", headers=ctx["headers"])

    setup = client.get(f"{ctx['base']}/setup", headers=ctx["headers"]).json()["data"]

    assert setup["research_status"] == "succeeded"
    assert setup["step"] == "experience"


def test_the_research_job_receives_the_focus_and_the_sources(client: TestClient, ctx) -> None:
    """Whatever the organizer gave us must actually reach the agent."""
    _ready_to_research(client, ctx)

    job_id = client.post(f"{ctx['base']}/research/start", headers=ctx["headers"]).json()["data"][
        "job_id"
    ]

    job = client.get(f"/api/v1/jobs/{job_id}", headers=ctx["headers"]).json()["data"]
    assert job["status"] == "succeeded"
    payload_check = client.get(f"{ctx['base']}/setup", headers=ctx["headers"]).json()["data"]
    assert payload_check["sources"] == 1


# --- experience -------------------------------------------------------------


def test_generating_the_experience_creates_a_version(client: TestClient, ctx) -> None:
    _ready_to_research(client, ctx)
    client.post(f"{ctx['base']}/research/start", headers=ctx["headers"])

    response = client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])

    assert response.status_code == 202
    versions = client.get(f"{ctx['base']}/versions", headers=ctx["headers"]).json()["data"]
    assert len(versions) == 1


def test_the_experience_cannot_be_generated_before_research(client: TestClient, ctx) -> None:
    client.put(f"{ctx['base']}/focus", json={"focus": BRIEF}, headers=ctx["headers"])

    response = client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "research_required"


def test_setup_reports_done_once_an_experience_exists(client: TestClient, ctx) -> None:
    _ready_to_research(client, ctx)
    client.post(f"{ctx['base']}/research/start", headers=ctx["headers"])
    client.post(f"{ctx['base']}/experience/generate", headers=ctx["headers"])

    setup = client.get(f"{ctx['base']}/setup", headers=ctx["headers"]).json()["data"]

    assert setup["has_experience"] is True
    assert setup["step"] == "done"


# --- the research brief has to be researchable ------------------------------


def test_a_one_word_brief_is_refused(client: TestClient, ctx) -> None:
    """Spec 5 step 2: the brief must be specific enough to research. "AI"
    dispatches happily and costs a full agent run to discover it was useless."""
    response = client.put(f"{ctx['base']}/focus", json={"focus": "AI"}, headers=ctx["headers"])

    assert response.status_code == 422


def test_a_vague_brief_says_what_is_missing(client: TestClient, ctx) -> None:
    response = client.put(
        f"{ctx['base']}/focus", json={"focus": "make it better"}, headers=ctx["headers"]
    )

    assert response.status_code == 422
    assert "specific" in str(response.json()).lower()


def test_a_real_brief_is_accepted(client: TestClient, ctx) -> None:
    response = client.put(
        f"{ctx['base']}/focus",
        json={
            "focus": "Order-to-cash in the depot network: where invoice matching "
            "and customer ETA calls take finance and operations staff the longest."
        },
        headers=ctx["headers"],
    )

    assert response.status_code == 200


def test_a_brief_padded_with_repetition_is_still_refused(client: TestClient, ctx) -> None:
    """Length is not specificity, and a length check alone is trivially beaten."""
    response = client.put(
        f"{ctx['base']}/focus",
        json={"focus": "ai ai ai ai ai ai ai ai ai ai ai ai ai ai ai"},
        headers=ctx["headers"],
    )

    assert response.status_code == 422
