"""Lists that grow have a ceiling and a way past it.

Every list endpoint returned every row it had. At forty people that is 7KB and
nobody notices; a workspace with a year of sessions in it degrades with no
ceiling, and the run console re-fetches these while someone is standing in
front of a room.

The contract stays `{ success, data, error }` with `data` as an array — the
envelope is not the place to put paging metadata. The client asks for the next
page by passing the `created_at` of the oldest row it already has, which is
stable under insertion in a way an offset is not: contributions arrive while
the facilitator is reading, and offset paging would show them a row twice.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import PainPoint, Participant
from app.paging import MAX_LIMIT


@pytest.fixture(name="room")
def room_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    headers = {"X-Dev-User": user.email}
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Acme AI Day"},
        headers=headers,
    ).json()["data"]
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"
    client.post(f"{base}/live", headers=headers)
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "dana@acme.com"},
    )
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


def _contribute(client: TestClient, n: int) -> None:
    for i in range(n):
        client.post(
            "/api/v1/pain-points",
            json={"text": f"Contribution {i:03d}", "category": "pain_point"},
        )


def _page(client: TestClient, room, path: str, **params) -> list[dict]:  # type: ignore[no-untyped-def]
    response = client.get(f"{room['base']}{path}", params=params, headers=room["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


# --- the ceiling ------------------------------------------------------------


def test_a_list_is_capped_even_when_nobody_asks(client: TestClient, room) -> None:
    _contribute(client, 60)

    rows = _page(client, room, "/pain-points")

    assert len(rows) == 50, "the default is a page, not everything"


def test_the_caller_can_ask_for_fewer(client: TestClient, room) -> None:
    _contribute(client, 10)

    assert len(_page(client, room, "/pain-points", limit=3)) == 3


def test_the_caller_cannot_ask_for_everything(client: TestClient, room) -> None:
    """A limit the client picks is a limit an attacker picks."""
    response = client.get(
        f"{room['base']}/pain-points", params={"limit": 100_000}, headers=room["headers"]
    )

    assert response.status_code == 422


def test_the_ceiling_is_the_ceiling(client: TestClient, room, session) -> None:
    # Seeded rather than posted: 220 writes is more than the rate limit allows,
    # and this test is about the read ceiling, not the write one.
    participant = session.scalar(select(Participant))
    session.add_all(
        PainPoint(
            workspace_id=room["workspace"].id,
            workshop_id=uuid.UUID(room["workshop"]["id"]),
            participant_id=participant.id,
            text=f"Seeded {i:03d}",
            category="pain_point",
            source="floating",
        )
        for i in range(MAX_LIMIT + 20)
    )
    session.commit()

    rows = _page(client, room, "/pain-points", limit=MAX_LIMIT)

    assert len(rows) == MAX_LIMIT


# --- getting past it --------------------------------------------------------


def test_the_next_page_carries_on_where_the_last_one_stopped(
    client: TestClient, room
) -> None:
    _contribute(client, 12)

    first = _page(client, room, "/pain-points", limit=5)
    second = _page(
        client, room, "/pain-points",
        limit=5, before=first[-1]["created_at"], before_id=first[-1]["id"],
    )

    assert len(second) == 5
    assert {r["id"] for r in first}.isdisjoint({r["id"] for r in second}), "no row twice"


def test_paging_reaches_the_end_and_stops(client: TestClient, room) -> None:
    _contribute(client, 7)

    seen: list[dict] = []
    cursor = None
    for _ in range(10):  # generous; it should finish in two
        params = {"limit": 5}
        if cursor:
            params["before"], params["before_id"] = cursor
        page = _page(client, room, "/pain-points", **params)
        if not page:
            break
        seen.extend(page)
        cursor = (page[-1]["created_at"], page[-1]["id"])

    assert len(seen) == 7
    assert len({r["id"] for r in seen}) == 7


def test_a_row_arriving_mid_read_does_not_shift_the_page(
    client: TestClient, room
) -> None:
    """The reason this is a cursor and not an offset.

    Contributions land while the facilitator is reading. With an offset, a new
    row at the top pushes everything down and page two repeats a row from
    page one.
    """
    _contribute(client, 10)
    first = _page(client, room, "/pain-points", limit=5)

    _contribute(client, 3)  # the room keeps typing
    second = _page(
        client, room, "/pain-points",
        limit=5, before=first[-1]["created_at"], before_id=first[-1]["id"],
    )

    assert {r["id"] for r in first}.isdisjoint({r["id"] for r in second})


def test_a_junk_cursor_is_rejected_rather_than_ignored(client: TestClient, room) -> None:
    response = client.get(
        f"{room['base']}/pain-points", params={"before": "yesterday"}, headers=room["headers"]
    )

    assert response.status_code == 422


# --- the same rule everywhere it matters ------------------------------------


def test_questions_are_paged(client: TestClient, room) -> None:
    for i in range(55):
        client.post("/api/v1/questions", json={"text": f"Question {i:03d}?"})

    assert len(_page(client, room, "/questions")) == 50


def test_versions_are_paged(client: TestClient, room) -> None:
    for i in range(55):
        client.post(
            f"{room['base']}/versions",
            json={"html": f"<!doctype html><html><body><p>{i}</p></body></html>"},
            headers=room["headers"],
        )

    assert len(_page(client, room, "/versions")) == 50


def test_workshops_are_paged(client: TestClient, room) -> None:
    workspace = room["workspace"]
    for i in range(55):
        client.post(
            f"/api/v1/workspaces/{workspace.id}/workshops",
            json={"title": f"Workshop {i:03d}"},
            headers=room["headers"],
        )

    response = client.get(
        f"/api/v1/workspaces/{workspace.id}/workshops", headers=room["headers"]
    )

    assert len(response.json()["data"]) == 50


def test_opportunities_are_paged(client: TestClient, room) -> None:
    for i in range(55):
        client.post(
            f"{room['base']}/opportunities",
            json={"title": f"Opportunity {i:03d}"},
            headers=room["headers"],
        )

    assert len(_page(client, room, "/opportunities")) == 50


def test_a_participants_own_contributions_are_paged_too(client: TestClient, room) -> None:
    _contribute(client, 60)

    mine = client.get("/api/v1/pain-points/mine").json()["data"]

    assert len(mine) == 50
