"""When attendees can actually get in.

Two things decide it, and the organizer controls both:

  * the schedule — a workshop is open during its slot and shut outside it
  * the manual switch — Enable or Disable overrides the schedule either way

The switch wins, deliberately. A session that runs long should not lock the
room, and a workshop launched by mistake should shut immediately rather than
at the end of a window someone typed in a week ago.

The gate is enforced on every participant request, not only at join. Otherwise
"disable" means "nobody new gets in" while the people already inside keep
going, which is not what the word means.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient


def _at(**delta: float) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


@pytest.fixture(name="ctx")
def ctx_fixture(client: TestClient, make_workspace):  # type: ignore[no-untyped-def]
    workspace, user = make_workspace("Acme", "acme@tilicho.in")
    headers = {"X-Dev-User": user.email}
    return {"workspace": workspace, "headers": headers}


def _make(client: TestClient, ctx, **body) -> dict:  # type: ignore[no-untyped-def]
    payload = {"title": "Acme AI Day", **body}
    return client.post(
        f"/api/v1/workspaces/{ctx['workspace'].id}/workshops",
        json=payload,
        headers=ctx["headers"],
    ).json()["data"]


def _base(ctx, workshop) -> str:  # type: ignore[no-untyped-def]
    return f"/api/v1/workspaces/{ctx['workspace'].id}/workshops/{workshop['id']}"


def _launch(client: TestClient, ctx, workshop) -> dict:  # type: ignore[no-untyped-def]
    return client.post(f"{_base(ctx, workshop)}/live", headers=ctx["headers"]).json()["data"]


def _join(client: TestClient, workshop):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/join",
        json={"join_code": workshop["join_code"], "name": "Dev", "email": "attendee@acme.com"},
    )


# --- scheduling at creation -------------------------------------------------


def test_a_workshop_can_be_scheduled_when_it_is_created(client: TestClient, ctx) -> None:
    start = _at(days=1)

    workshop = _make(client, ctx, scheduled_at=start, duration_minutes=180)

    assert workshop["scheduled_at"] is not None
    assert workshop["duration_minutes"] == 180


def test_the_window_end_is_derived_from_the_duration(client: TestClient, ctx) -> None:
    """The organizer gives a start and a length; the end is arithmetic, not a third field."""
    workshop = _make(client, ctx, scheduled_at=_at(hours=1), duration_minutes=120)

    starts = datetime.fromisoformat(workshop["scheduled_at"])
    ends = datetime.fromisoformat(workshop["scheduled_ends_at"])

    assert ends - starts == timedelta(minutes=120)


def test_a_workshop_with_no_schedule_has_no_window(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx)

    assert workshop["scheduled_at"] is None
    assert workshop["scheduled_ends_at"] is None


# --- the schedule governs admission -----------------------------------------


def test_attendees_cannot_join_before_the_slot(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(days=1), duration_minutes=60)
    _launch(client, ctx, workshop)

    response = _join(client, workshop)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "workshop_not_open"


def test_attendees_can_join_during_the_slot(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(minutes=-10), duration_minutes=60)
    _launch(client, ctx, workshop)

    assert _join(client, workshop).status_code == 200


def test_attendees_cannot_join_after_the_slot(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(hours=-5), duration_minutes=60)
    _launch(client, ctx, workshop)

    response = _join(client, workshop)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "workshop_not_open"


def test_an_unscheduled_workshop_is_open_once_launched(client: TestClient, ctx) -> None:
    """No schedule means nobody set a window — not that the window is empty."""
    workshop = _make(client, ctx)
    _launch(client, ctx, workshop)

    assert _join(client, workshop).status_code == 200


def test_a_workshop_that_was_never_launched_is_shut_whatever_the_clock_says(
    client: TestClient, ctx
) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(minutes=-10), duration_minutes=60)

    response = _join(client, workshop)

    assert response.status_code == 409


# --- the manual switch overrides it -----------------------------------------


def test_enabling_opens_a_workshop_outside_its_slot(client: TestClient, ctx) -> None:
    """The session ran long. The room should not lock because the clock says so."""
    workshop = _make(client, ctx, scheduled_at=_at(hours=-5), duration_minutes=60)
    _launch(client, ctx, workshop)

    client.put(
        f"{_base(ctx, workshop)}/admission", json={"admission": "enabled"}, headers=ctx["headers"]
    )

    assert _join(client, workshop).status_code == 200


def test_disabling_shuts_a_workshop_inside_its_slot(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(minutes=-10), duration_minutes=60)
    _launch(client, ctx, workshop)

    client.put(
        f"{_base(ctx, workshop)}/admission", json={"admission": "disabled"}, headers=ctx["headers"]
    )

    response = _join(client, workshop)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "workshop_not_open"


def test_handing_control_back_to_the_schedule(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(days=1), duration_minutes=60)
    _launch(client, ctx, workshop)
    client.put(
        f"{_base(ctx, workshop)}/admission", json={"admission": "enabled"}, headers=ctx["headers"]
    )

    client.put(
        f"{_base(ctx, workshop)}/admission",
        json={"admission": "scheduled"},
        headers=ctx["headers"],
    )

    # Back under the schedule, and the slot is tomorrow.
    assert _join(client, workshop).status_code == 409


def test_admission_defaults_to_following_the_schedule(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx)

    assert workshop["admission"] == "scheduled"


def test_an_unknown_admission_value_is_rejected(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx)

    response = client.put(
        f"{_base(ctx, workshop)}/admission", json={"admission": "maybe"}, headers=ctx["headers"]
    )

    assert response.status_code == 422


def test_admission_is_tenant_scoped(client: TestClient, ctx, make_workspace) -> None:
    workshop = _make(client, ctx)
    _, intruder = make_workspace("Globex", "globex@tilicho.in")

    response = client.put(
        f"{_base(ctx, workshop)}/admission",
        json={"admission": "enabled"},
        headers={"X-Dev-User": intruder.email},
    )

    assert response.status_code == 404


# --- the organizer can see where it stands ----------------------------------


def test_the_workshop_reports_whether_attendees_can_get_in(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(days=1), duration_minutes=60)
    assert workshop["open_to_attendees"] is False

    live = _launch(client, ctx, workshop)
    assert live["open_to_attendees"] is False, "launched, but the slot has not arrived"

    opened = client.put(
        f"{_base(ctx, workshop)}/admission", json={"admission": "enabled"}, headers=ctx["headers"]
    ).json()["data"]
    assert opened["open_to_attendees"] is True


# --- disabling ejects the people already inside -----------------------------


def test_disabling_cuts_off_a_participant_who_already_joined(client: TestClient, ctx) -> None:
    """Otherwise "disable" only means "no new arrivals", which is not the word."""
    workshop = _make(client, ctx)
    _launch(client, ctx, workshop)
    assert _join(client, workshop).status_code == 200
    assert client.get("/api/v1/me").status_code == 200

    client.put(
        f"{_base(ctx, workshop)}/admission", json={"admission": "disabled"}, headers=ctx["headers"]
    )

    response = client.get("/api/v1/me")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "workshop_not_open"


def test_a_participant_is_cut_off_when_the_slot_ends(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(minutes=-10), duration_minutes=60)
    _launch(client, ctx, workshop)
    assert _join(client, workshop).status_code == 200

    # The organizer shortens the session to one that has already finished.
    client.put(
        f"{_base(ctx, workshop)}/schedule",
        json={"scheduled_at": _at(hours=-5), "duration_minutes": 60},
        headers=ctx["headers"],
    )

    assert client.get("/api/v1/me").status_code == 409


# --- the schedule can be changed after the fact -----------------------------


def test_the_schedule_can_be_set_after_creation(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx)
    start = _at(days=2)

    updated = client.put(
        f"{_base(ctx, workshop)}/schedule",
        json={"scheduled_at": start, "duration_minutes": 90},
        headers=ctx["headers"],
    ).json()["data"]

    assert updated["duration_minutes"] == 90
    assert updated["scheduled_ends_at"] is not None


def test_the_schedule_can_be_cleared(client: TestClient, ctx) -> None:
    workshop = _make(client, ctx, scheduled_at=_at(days=1), duration_minutes=60)

    updated = client.put(
        f"{_base(ctx, workshop)}/schedule",
        json={"scheduled_at": None, "duration_minutes": None},
        headers=ctx["headers"],
    ).json()["data"]

    assert updated["scheduled_at"] is None
    assert updated["scheduled_ends_at"] is None


def test_a_schedule_without_a_duration_is_rejected(client: TestClient, ctx) -> None:
    """A start with no length has no end, so the window could never close."""
    workshop = _make(client, ctx)

    response = client.put(
        f"{_base(ctx, workshop)}/schedule",
        json={"scheduled_at": _at(days=1), "duration_minutes": None},
        headers=ctx["headers"],
    )

    assert response.status_code == 422


def _draft(client: TestClient, ctx) -> str:  # type: ignore[no-untyped-def]
    return _base(ctx, _make(client, ctx))


def _live(client: TestClient, ctx) -> str:  # type: ignore[no-untyped-def]
    workshop = _make(client, ctx)
    _launch(client, ctx, workshop)
    return _base(ctx, workshop)


def _scheduled(client: TestClient, ctx, *, minutes_ago: float, duration: int) -> dict:  # type: ignore[no-untyped-def]
    """A launched workshop whose slot started `minutes_ago` minutes ago."""
    workshop = _make(
        client, ctx, scheduled_at=_at(minutes=-minutes_ago), duration_minutes=duration
    )
    return _launch(client, ctx, workshop)


# --- why the room is shut ---------------------------------------------------


def test_the_end_of_the_window_is_the_end(client: TestClient, ctx) -> None:
    """Spec 4.3 says start <= now < end. The last second of a slot belongs to
    the slot after it, not to two slots at once."""
    workshop = _scheduled(client, ctx, minutes_ago=180, duration=180)

    assert workshop["open_to_attendees"] is False


def test_a_launched_open_workshop_gives_no_reason_because_it_is_open(
    client: TestClient, ctx
) -> None:
    base = _live(client, ctx)
    workshop = client.put(
        f"{base}/admission", json={"admission": "enabled"}, headers=ctx["headers"]
    ).json()["data"]

    assert workshop["open_to_attendees"] is True
    assert workshop["closed_reason"] is None


def test_a_draft_says_it_is_the_launch_that_is_missing(client: TestClient, ctx) -> None:
    """The one place the build departs from spec 4.3: ENABLED does not open a
    workshop that was never launched. Silently disagreeing with the switch the
    organizer just pressed is what made this a bug rather than a rule."""
    base = _draft(client, ctx)

    workshop = client.put(
        f"{base}/admission", json={"admission": "enabled"}, headers=ctx["headers"]
    ).json()["data"]

    assert workshop["open_to_attendees"] is False
    assert workshop["closed_reason"] == "not_launched"


def test_a_workshop_shut_by_hand_says_so(client: TestClient, ctx) -> None:
    base = _live(client, ctx)

    workshop = client.put(
        f"{base}/admission", json={"admission": "disabled"}, headers=ctx["headers"]
    ).json()["data"]

    assert workshop["closed_reason"] == "disabled_by_organizer"


def test_a_workshop_outside_its_slot_says_which_side_of_it(client: TestClient, ctx) -> None:
    before = _scheduled(client, ctx, minutes_ago=-120, duration=60)
    after = _scheduled(client, ctx, minutes_ago=180, duration=60)

    assert before["closed_reason"] == "before_the_window"
    assert after["closed_reason"] == "after_the_window"
