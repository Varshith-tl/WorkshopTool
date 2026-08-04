"""Connected workshops — a follow-up session that builds on earlier ones.

Two origins: `new` starts from nothing, `connected` names one or more earlier
workshops whose research, contributions and opportunities feed the next round
of research rather than starting from a blank page.

Sources must live in the same workspace. A workspace is one customer
engagement, so connecting across workspaces would mean one customer's research
informing another's workshop — the isolation the PRD promises, broken. The
guard returns 404 rather than 403, because existence is tenant information.
"""

import io

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(name="ws")
def ws_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    return workspace, {"X-Dev-User": user.email}


def _workshop(client: TestClient, ws, title: str, **extra) -> dict:
    workspace, headers = ws
    return client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": title, **extra},
        headers=headers,
    ).json()["data"]


# --- origins ----------------------------------------------------------------


def test_a_workshop_defaults_to_a_new_origin(client: TestClient, ws) -> None:
    workshop = _workshop(client, ws, "First session")

    assert workshop["origin"] == "new"
    assert workshop["source_workshop_ids"] == []


def test_a_connected_workshop_records_its_sources(client: TestClient, ws) -> None:
    first = _workshop(client, ws, "Discovery")
    second = _workshop(client, ws, "Deep dive")

    third = _workshop(
        client,
        ws,
        "Follow-up",
        origin="connected",
        source_workshop_ids=[first["id"], second["id"]],
    )

    assert third["origin"] == "connected"
    assert sorted(third["source_workshop_ids"]) == sorted([first["id"], second["id"]])


def test_connected_requires_at_least_one_source(client: TestClient, ws) -> None:
    workspace, headers = ws

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Follow-up", "origin": "connected", "source_workshop_ids": []},
        headers=headers,
    )

    assert response.status_code == 422


def test_sources_on_a_new_workshop_are_rejected(client: TestClient, ws) -> None:
    """Naming sources but calling it `new` is a contradiction, not a default."""
    workspace, headers = ws
    first = _workshop(client, ws, "Discovery")

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Second", "origin": "new", "source_workshop_ids": [first["id"]]},
        headers=headers,
    )

    assert response.status_code == 422


def test_duplicate_sources_are_deduped(client: TestClient, ws) -> None:
    first = _workshop(client, ws, "Discovery")

    second = _workshop(
        client,
        ws,
        "Follow-up",
        origin="connected",
        source_workshop_ids=[first["id"], first["id"]],
    )

    assert second["source_workshop_ids"] == [first["id"]]


def test_cannot_connect_to_a_workshop_in_another_workspace(
    client: TestClient, ws, make_workspace
) -> None:
    workspace, headers = ws
    other_workspace, other_user = make_workspace("Globex", "globex@tilicho.in")
    theirs = client.post(
        f"/api/v1/workspaces/{other_workspace.id}/workshops",
        json={"title": "Globex session"},
        headers={"X-Dev-User": other_user.email},
    ).json()["data"]

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={
            "title": "Sneaky follow-up",
            "origin": "connected",
            "source_workshop_ids": [theirs["id"]],
        },
        headers=headers,
    )

    assert response.status_code == 404, "cross-workspace source must 404, not 403"


def test_an_unknown_source_is_rejected(client: TestClient, ws) -> None:
    workspace, headers = ws

    response = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={
            "title": "Follow-up",
            "origin": "connected",
            "source_workshop_ids": ["00000000-0000-0000-0000-000000000000"],
        },
        headers=headers,
    )

    assert response.status_code == 404


# --- research context -------------------------------------------------------


def _seed_source(client: TestClient, ws, title: str) -> dict:
    """A workshop with research, a document, a contribution and an opportunity."""
    workspace, headers = ws
    workshop = _workshop(client, ws, title)
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"

    client.post(
        f"{base}/research",
        json={"fields": {"company_overview": f"{title} overview.", "industry": "Logistics"}},
        headers=headers,
    )
    client.post(
        f"/api/v1/workspaces/{workspace.id}/documents",
        files={"file": ("brief.txt", io.BytesIO(b"Acme runs 40 depots."), "text/plain")},
        headers=headers,
    )
    client.post(f"{base}/live", headers=headers)
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": f"d-{title}@acme.com"},
    )
    client.post(
        "/api/v1/pain-points",
        json={"text": f"{title}: month-end close is slow", "category": "manual_process"},
    )
    client.post(
        f"{base}/opportunities",
        json={"title": f"{title}: automate close", "summary": "Nine days to close."},
        headers=headers,
    )
    return workshop


def test_research_context_gathers_everything_from_the_sources(client: TestClient, ws) -> None:
    workspace, headers = ws
    source = _seed_source(client, ws, "Discovery")
    follow_up = _workshop(
        client, ws, "Follow-up", origin="connected", source_workshop_ids=[source["id"]]
    )

    context = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{follow_up['id']}/research-context",
        headers=headers,
    ).json()["data"]

    assert len(context["sources"]) == 1
    entry = context["sources"][0]
    assert entry["title"] == "Discovery"
    assert {f["path"] for f in entry["research"]} == {"company_overview", "industry"}
    assert entry["pain_points"][0]["text"].startswith("Discovery:")
    assert entry["opportunities"][0]["title"].startswith("Discovery:")
    assert context["totals"]["research_fields"] == 2
    assert context["totals"]["pain_points"] == 1


def test_research_context_merges_multiple_sources(client: TestClient, ws) -> None:
    workspace, headers = ws
    first = _seed_source(client, ws, "Discovery")
    second = _seed_source(client, ws, "Deep dive")
    follow_up = _workshop(
        client,
        ws,
        "Follow-up",
        origin="connected",
        source_workshop_ids=[first["id"], second["id"]],
    )

    context = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{follow_up['id']}/research-context",
        headers=headers,
    ).json()["data"]

    assert sorted(s["title"] for s in context["sources"]) == ["Deep dive", "Discovery"]
    assert context["totals"]["research_fields"] == 4
    assert context["totals"]["opportunities"] == 2


def test_every_inherited_item_says_which_workshop_it_came_from(
    client: TestClient, ws
) -> None:
    """A follow-up room will ask 'who said that?'. The answer must survive."""
    workspace, headers = ws
    source = _seed_source(client, ws, "Discovery")
    follow_up = _workshop(
        client, ws, "Follow-up", origin="connected", source_workshop_ids=[source["id"]]
    )

    context = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{follow_up['id']}/research-context",
        headers=headers,
    ).json()["data"]

    assert context["sources"][0]["workshop_id"] == source["id"]


def test_a_new_workshop_has_an_empty_context(client: TestClient, ws) -> None:
    workspace, headers = ws
    _seed_source(client, ws, "Discovery")
    fresh = _workshop(client, ws, "Unrelated")

    context = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{fresh['id']}/research-context",
        headers=headers,
    ).json()["data"]

    assert context["sources"] == []
    assert context["totals"]["research_fields"] == 0


def test_research_context_is_tenant_scoped(client: TestClient, ws, make_workspace) -> None:
    workspace, _ = ws
    source = _seed_source(client, ws, "Discovery")
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{source['id']}/research-context",
        headers={"X-Dev-User": intruder.email},
    )

    assert response.status_code == 404


# --- workshop-scoped research ----------------------------------------------


def test_research_is_scoped_to_the_workshop_that_ran_it(client: TestClient, ws) -> None:
    """Two workshops in one workspace must not see each other's research by accident."""
    workspace, headers = ws
    first = _workshop(client, ws, "Discovery")
    second = _workshop(client, ws, "Deep dive")

    client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops/{first['id']}/research",
        json={"fields": {"company_overview": "From the first session."}},
        headers=headers,
    )

    theirs = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops/{second['id']}/research", headers=headers
    ).json()["data"]

    assert theirs == []
