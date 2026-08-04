"""The edges of the admission window, exactly.

Going through the API cannot pin these down: by the time a request is served,
"now" has moved. The rule is arithmetic, so it is tested as arithmetic.
"""

from datetime import UTC, datetime, timedelta

from app.models import Workshop

START = datetime(2026, 9, 14, 10, 0, tzinfo=UTC)


def _workshop(**overrides) -> Workshop:  # type: ignore[no-untyped-def]
    fields = {
        "status": "live",
        "admission": "scheduled",
        "scheduled_at": START,
        "duration_minutes": 180,
        **overrides,
    }
    return Workshop(**fields)


def test_the_first_instant_of_the_slot_is_inside_it() -> None:
    assert _workshop().is_open_to_attendees(START) is True


def test_the_last_instant_of_the_slot_is_outside_it() -> None:
    """Spec 4.3: start <= now < end. Otherwise a moment belongs to two slots."""
    ends = START + timedelta(minutes=180)

    assert _workshop().is_open_to_attendees(ends) is False
    assert _workshop().why_closed(ends) == "after_the_window"


def test_a_moment_before_the_slot_says_which_side() -> None:
    assert _workshop().why_closed(START - timedelta(seconds=1)) == "before_the_window"


def test_the_last_second_of_the_slot_is_still_inside_it() -> None:
    ends = START + timedelta(minutes=180)

    assert _workshop().is_open_to_attendees(ends - timedelta(seconds=1)) is True


def test_an_override_ignores_the_clock_entirely() -> None:
    long_after = START + timedelta(days=30)

    assert _workshop(admission="enabled").is_open_to_attendees(long_after) is True
    assert _workshop(admission="disabled").is_open_to_attendees(START) is False


def test_an_unlaunched_workshop_says_it_is_the_launch_that_is_missing() -> None:
    assert _workshop(status="draft", admission="enabled").why_closed(START) == "not_launched"
