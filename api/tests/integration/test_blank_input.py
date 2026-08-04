"""Text that is technically present and actually empty.

`min_length=1` counts characters, not content, so every free-text field in the
product accepted a string of spaces. It is not a cosmetic problem: a
whitespace contribution becomes a row in the backlog, gets grouped, counts
towards a theme's contribution total, and can end up as the theme's own title.
A blank question sits in the FIFO queue forever because there is nothing to
read and nothing to answer.

One rule, applied at the boundary: text is what is left after stripping it.
"""

import pytest
from fastapi.testclient import TestClient

BRIEF = (
    "Order to cash across the depot network: where invoice matching and "
    "customer ETA calls cost finance and operations staff the most time."
)

BLANK = ["   ", "\t", "\n\n", "   "]


@pytest.fixture(name="room")
def room_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Harborline", "consultant@tilicho.in")
    headers = {"X-Dev-User": user.email}
    workshop = client.post(
        f"/api/v1/workspaces/{workspace.id}/workshops",
        json={"title": "Enterprise AI Discovery"},
        headers=headers,
    ).json()["data"]
    base = f"/api/v1/workspaces/{workspace.id}/workshops/{workshop['id']}"
    client.post(f"{base}/live", headers=headers)
    client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dana", "email": "d@h.com"},
    )
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


@pytest.mark.parametrize("blank", BLANK)
def test_a_contribution_of_whitespace_is_refused(client: TestClient, room, blank) -> None:
    response = client.post(
        "/api/v1/pain-points", json={"text": blank, "category": "pain_point"}
    )

    assert response.status_code == 422


def test_a_question_of_whitespace_is_refused(client: TestClient, room) -> None:
    assert client.post("/api/v1/questions", json={"text": "   "}).status_code == 422


def test_a_poll_with_a_blank_question_is_refused(client: TestClient, room) -> None:
    response = client.post(
        f"{room['base']}/polls",
        json={"question": "   ", "options": ["Finance", "Ops"]},
        headers=room["headers"],
    )

    assert response.status_code == 422


def test_a_poll_option_of_whitespace_is_refused(client: TestClient, room) -> None:
    """Two options where one is blank is a one-option poll wearing a disguise."""
    response = client.post(
        f"{room['base']}/polls",
        json={"question": "Where does AI help?", "options": ["Finance", "  "]},
        headers=room["headers"],
    )

    assert response.status_code == 422


def test_a_blank_exercise_is_refused(client: TestClient, room) -> None:
    response = client.post(
        f"{room['base']}/exercises",
        json={
            "title": "  ",
            "instructions": "  ",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
        headers=room["headers"],
    )

    assert response.status_code == 422


def test_a_blank_workshop_title_is_refused(client: TestClient, room) -> None:
    response = client.post(
        f"/api/v1/workspaces/{room['workspace'].id}/workshops",
        json={"title": "   "},
        headers=room["headers"],
    )

    assert response.status_code == 422


def test_a_blank_workspace_name_is_refused(client: TestClient, room) -> None:
    response = client.post(
        "/api/v1/workspaces", json={"name": "   "}, headers=room["headers"]
    )

    assert response.status_code == 422


def test_a_blank_reflection_is_refused(client: TestClient, room) -> None:
    exercise = client.post(
        f"{room['base']}/exercises",
        json={
            "title": "Summarise a contract",
            "instructions": "Paste one in.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
        headers=room["headers"],
    ).json()["data"]
    client.post(f"{room['base']}/exercises/{exercise['id']}/activate", headers=room["headers"])

    response = client.post(
        f"/api/v1/session/exercises/{exercise['id']}/reflection",
        json={"what_i_tried": "  ", "what_i_noticed": "  "},
    )

    assert response.status_code == 422


def test_text_is_stored_stripped(client: TestClient, room) -> None:
    """Otherwise the same contribution arrives twice — once with a trailing
    space — and groups as two."""
    created = client.post(
        "/api/v1/pain-points",
        json={"text": "  Invoice matching is manual  ", "category": "pain_point"},
    ).json()["data"]

    assert created["text"] == "Invoice matching is manual"


def test_a_blank_opportunity_title_is_refused(client: TestClient, room) -> None:
    response = client.post(
        f"{room['base']}/opportunities", json={"title": "   "}, headers=room["headers"]
    )

    assert response.status_code == 422
