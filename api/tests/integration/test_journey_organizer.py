"""One workshop, start to finish, from the organizer's chair.

The other suites test each surface on its own. This one walks the path in the
order a consultant actually walks it, because most of what goes wrong lives
between the steps rather than inside them — a workshop that is launched but has
nothing published, research that never reaches the generator, a room that is
open before anyone meant it to be.

Each step asserts what the organizer would see on screen at that moment.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

#: A brief the research agent has somewhere to start from — see services/brief.py.
BRIEF = (
    "Order to cash across the depot network: where invoice matching and "
    "customer ETA calls cost finance and operations staff the most time."
)


def _at(**delta: float) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


@pytest.fixture(name="org")
def org_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Harborline Logistics", "consultant@tilicho.in")
    return {"workspace": workspace, "headers": {"X-Dev-User": user.email}}


class TestTheOrganizerJourney:
    """Read top to bottom: this is the product's happy path."""

    def test_01_a_workspace_holds_one_customer_engagement(self, client: TestClient, org) -> None:
        listed = client.get("/api/v1/workspaces", headers=org["headers"]).json()["data"]

        assert [w["name"] for w in listed] == ["Harborline Logistics"]

    def test_02_a_workshop_can_be_scheduled_as_it_is_created(
        self, client: TestClient, org
    ) -> None:
        workshop = client.post(
            f"/api/v1/workspaces/{org['workspace'].id}/workshops",
            json={"title": "Enterprise AI Discovery", "scheduled_at": _at(days=7),
                  "duration_minutes": 180},
            headers=org["headers"],
        ).json()["data"]

        assert workshop["status"] == "draft"
        assert workshop["admission"] == "scheduled"
        assert workshop["scheduled_ends_at"] is not None
        assert workshop["open_to_attendees"] is False, "a draft is nobody's room yet"

    def test_03_setup_says_what_to_do_next(self, client: TestClient, org) -> None:
        base = _new_workshop(client, org)

        setup = client.get(f"{base}/setup", headers=org["headers"]).json()["data"]

        assert setup["step"] == "focus"
        assert setup["research_status"] == "not_started"

    def test_04_the_focus_and_the_material_go_in_together(
        self, client: TestClient, org
    ) -> None:
        base = _new_workshop(client, org)

        client.put(
            f"{base}/focus",
            json={"focus": BRIEF},
            headers=org["headers"],
        )
        client.post(
            f"{base}/sources/text",
            json={"title": "Intro call notes", "text": "They run 40 depots."},
            headers=org["headers"],
        )

        setup = client.get(f"{base}/setup", headers=org["headers"]).json()["data"]
        assert setup["step"] == "research"
        assert setup["sources"] == 1

    def test_05_research_cannot_start_without_a_focus(self, client: TestClient, org) -> None:
        base = _new_workshop(client, org)

        response = client.post(f"{base}/research/start", headers=org["headers"])

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "focus_required"

    def test_06_research_lands_as_fields_the_consultant_can_correct(
        self, client: TestClient, org
    ) -> None:
        base = _ready_for_research(client, org)

        client.post(f"{base}/research/start", headers=org["headers"])

        fields = client.get(f"{base}/research", headers=org["headers"]).json()["data"]
        assert fields, "research must arrive as editable fields, not an opaque blob"
        assert all(f["source"] == "ai" for f in fields)

    def test_07_the_experience_cannot_be_generated_before_the_research(
        self, client: TestClient, org
    ) -> None:
        base = _ready_for_research(client, org)

        response = client.post(f"{base}/experience/generate", headers=org["headers"])

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "research_required"

    def test_08_generating_the_experience_publishes_it(self, client: TestClient, org) -> None:
        base = _researched(client, org)

        client.post(f"{base}/experience/generate", headers=org["headers"])

        versions = client.get(f"{base}/versions", headers=org["headers"]).json()["data"]
        assert len(versions) == 1
        assert versions[0]["enabled_at"] is not None, "nothing to choose between, so show it"

    def test_09_asking_for_a_change_makes_a_version_rather_than_editing_one(
        self, client: TestClient, org
    ) -> None:
        base = _generated(client, org)
        first = client.get(f"{base}/versions", headers=org["headers"]).json()["data"][0]

        client.post(
            f"{base}/edit",
            json={"instruction": "Shorten the opening", "version_id": first["id"]},
            headers=org["headers"],
        )

        versions = client.get(f"{base}/versions", headers=org["headers"]).json()["data"]
        assert [v["ordinal"] for v in versions] == [1, 2], "the original is kept, not replaced"
        assert versions[0]["enabled_at"] is not None, "and stays the one the room sees"
        assert versions[1]["enabled_at"] is None, "the room does not move until you say so"

    def test_10_launching_opens_the_room_only_within_the_slot(
        self, client: TestClient, org
    ) -> None:
        base = _generated(client, org)
        client.put(
            f"{base}/schedule",
            json={"scheduled_at": _at(days=7), "duration_minutes": 180},
            headers=org["headers"],
        )

        live = client.post(f"{base}/live", headers=org["headers"]).json()["data"]

        assert live["status"] == "live"
        assert live["open_to_attendees"] is False, "launched, but the slot is a week away"

    def test_11_the_organizer_can_open_the_room_by_hand(self, client: TestClient, org) -> None:
        base = _generated(client, org)
        client.post(f"{base}/live", headers=org["headers"])

        opened = client.put(
            f"{base}/admission", json={"admission": "enabled"}, headers=org["headers"]
        ).json()["data"]

        assert opened["open_to_attendees"] is True

    def test_12_the_organizer_runs_the_room(self, client: TestClient, org) -> None:
        """Polls, questions and exercises are all facilitator-controlled."""
        base = _running(client, org)

        poll = client.post(
            f"{base}/polls",
            json={"question": "Where does AI help most?", "options": ["Finance", "Ops"]},
            headers=org["headers"],
        ).json()["data"]
        exercise = client.post(
            f"{base}/exercises",
            json={
                "title": "Summarise a meeting",
                "instructions": "Paste a transcript into Gemini.",
                "surface": "gemini",
                "deep_link": "https://gemini.google.com/app",
            },
            headers=org["headers"],
        ).json()["data"]

        assert poll["status"] == "draft", "a poll is not live the moment it is written"
        assert exercise["is_active"] is False, "nor is an exercise"

    def test_13_contributions_from_the_room_reach_the_organizer(
        self, client: TestClient, org
    ) -> None:
        base = _running(client, org)
        _attendee(client, org, base)
        client.post(
            "/api/v1/pain-points",
            json={"text": "Month-end close takes nine days", "category": "pain_point"},
        )

        points = client.get(f"{base}/pain-points", headers=org["headers"]).json()["data"]

        assert [p["text"] for p in points] == ["Month-end close takes nine days"]

    def test_14_the_backlog_is_ranked_by_what_the_room_scored(
        self, client: TestClient, org
    ) -> None:
        base = _running(client, org)
        low = _opportunity(client, org, base, "Tidy the intranet")
        high = _opportunity(client, org, base, "Automate invoice matching")
        for opportunity, value in ((low, 1), (high, 5)):
            client.post(
                f"{base}/opportunities/{opportunity['id']}/scores",
                json={"scores": {d: value for d in _DIMENSIONS}},
                headers=org["headers"],
            )

        backlog = client.get(f"{base}/opportunities", headers=org["headers"]).json()["data"]

        assert backlog[0]["title"] == "Automate invoice matching"

    def test_15_closing_the_room_ends_the_session(self, client: TestClient, org) -> None:
        base = _running(client, org)
        _attendee(client, org, base)

        client.put(f"{base}/admission", json={"admission": "disabled"}, headers=org["headers"])

        assert client.get("/api/v1/me").status_code == 409


# --- steps, as helpers so each test reads as one action ---------------------

# The six the API actually accepts — see schemas.Dimension.
_DIMENSIONS = [
    "business_value",
    "strategic_alignment",
    "technical_feasibility",
    "organizational_readiness",
    "risk",
    "expected_impact",
]


def _new_workshop(client: TestClient, org, **body) -> str:  # type: ignore[no-untyped-def]
    workshop = client.post(
        f"/api/v1/workspaces/{org['workspace'].id}/workshops",
        json={"title": "Enterprise AI Discovery", **body},
        headers=org["headers"],
    ).json()["data"]
    org["workshop"] = workshop
    return f"/api/v1/workspaces/{org['workspace'].id}/workshops/{workshop['id']}"


def _ready_for_research(client: TestClient, org) -> str:  # type: ignore[no-untyped-def]
    base = _new_workshop(client, org)
    client.put(f"{base}/focus", json={"focus": BRIEF}, headers=org["headers"])
    return base


def _researched(client: TestClient, org) -> str:  # type: ignore[no-untyped-def]
    base = _ready_for_research(client, org)
    client.post(f"{base}/research/start", headers=org["headers"])
    return base


def _generated(client: TestClient, org) -> str:  # type: ignore[no-untyped-def]
    base = _researched(client, org)
    client.post(f"{base}/experience/generate", headers=org["headers"])
    return base


def _running(client: TestClient, org) -> str:  # type: ignore[no-untyped-def]
    base = _generated(client, org)
    client.post(f"{base}/live", headers=org["headers"])
    return base


def _attendee(client: TestClient, org, base: str):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/join",
        json={
            "join_code": org["workshop"]["join_code"],
            "name": "Dana",
            "email": "dana@harborline.com",
        },
    )


def _opportunity(client: TestClient, org, base: str, title: str) -> dict:  # type: ignore[no-untyped-def]
    return client.post(
        f"{base}/opportunities",
        json={"title": title, "summary": "From the room."},
        headers=org["headers"],
    ).json()["data"]


# --- the organizer's own voice ----------------------------------------------


@pytest.fixture(name="room")
def room_fixture(client: TestClient, org):  # type: ignore[no-untyped-def]
    """A workshop with a base path, for the tests that are not the journey."""
    org["base"] = _new_workshop(client, org)
    return org


def test_the_organizer_can_add_something_the_room_said_out_loud(
    client: TestClient, room
) -> None:
    """Spec 2.1 grants the organizer both. Somebody says it from the floor
    without typing it, and it belongs in the backlog like anything else."""
    response = client.post(
        f"{room['base']}/pain-points",
        json={"text": "Month-end close takes nine days", "category": "manual_process"},
        headers=room["headers"],
    )

    assert response.status_code == 201
    assert response.json()["data"]["source"] == "facilitator"


def test_what_the_organizer_adds_does_not_count_as_a_voice(
    client: TestClient, room
) -> None:
    """Every figure in the economics is multiplied by the number of people who
    raised it. The facilitator is not one of them."""
    client.post(
        f"{room['base']}/pain-points",
        json={"text": "Month-end close takes nine days", "category": "manual_process"},
        headers=room["headers"],
    )
    client.post(
        f"{room['base']}/pain-points",
        json={"text": "Month-end close is nine days of spreadsheets", "category": "pain_point"},
        headers=room["headers"],
    )

    client.post(f"{room['base']}/cluster", headers=room["headers"])

    themes = client.get(f"{room['base']}/opportunities", headers=room["headers"]).json()["data"]
    assert sum(t["contribution_count"] for t in themes) == 2
    assert all(t["voices"] == 0 for t in themes), "nobody in the room raised it"


def test_the_organizer_can_ask_a_question_too(client: TestClient, room) -> None:
    response = client.post(
        f"{room['base']}/questions",
        json={"text": "Does anyone here own the invoice matching process?"},
        headers=room["headers"],
    )

    assert response.status_code == 201
    seen = client.get(f"{room['base']}/questions", headers=room["headers"]).json()["data"]
    assert [q["text"] for q in seen] == ["Does anyone here own the invoice matching process?"]


def test_a_question_the_organizer_asks_reaches_the_room(client: TestClient, room) -> None:
    client.post(f"{room['base']}/live", headers=room["headers"])
    client.post(
        f"{room['base']}/questions",
        json={"text": "Who owns invoice matching?"},
        headers=room["headers"],
    )
    client.post(
        "/api/v1/join",
        json={"join_code": room["workshop"]["join_code"], "name": "Dana", "email": "d@a.com"},
    )

    seen = client.get("/api/v1/session/questions").json()["data"]

    assert [q["text"] for q in seen] == ["Who owns invoice matching?"]
