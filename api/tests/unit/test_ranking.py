"""Priority, importance, and the sentence that explains them.

Two scores rather than one, because they answer different questions.
Importance is how much this matters — how much of the room raised it and what
it costs them. Priority is what to do first, which is importance tempered by
how easily it could actually be built.

A model where the two always agree would be one number printed twice, and the
ranking would carry no information the voice count does not already carry.
"""

from app.services.economics import Assumptions, model
from app.services.ranking import explain, rank


def _economics(**overrides):  # type: ignore[no-untyped-def]
    base = {
        "people_affected": 5,
        "hours_each_per_week": 4.0,
        "hourly_cost": 60.0,
        "automation_potential": 0.6,
        "build_cost": 60_000.0,
        "run_cost_ratio": 0.2,
    }
    return model(Assumptions(**{**base, **overrides}))


# --- the two scores ---------------------------------------------------------


def test_both_scores_stay_on_the_same_scale() -> None:
    scores = rank(voices=5, economics=_economics())

    for value in (scores.priority, scores.importance):
        assert 0 <= value <= 100


def test_more_of_the_room_raising_it_makes_it_more_important() -> None:
    quiet = rank(voices=1, economics=_economics(people_affected=1))
    loud = rank(voices=9, economics=_economics(people_affected=9))

    assert loud.importance > quiet.importance


def test_a_costlier_problem_is_more_important_at_the_same_volume() -> None:
    cheap = rank(voices=5, economics=_economics(hourly_cost=30))
    dear = rank(voices=5, economics=_economics(hourly_cost=200))

    assert dear.importance > cheap.importance


def test_the_easier_of_two_equally_important_things_is_done_first() -> None:
    """The whole reason priority is not just importance again."""
    hard = rank(voices=5, economics=_economics(automation_potential=0.2, build_cost=400_000))
    easy = rank(voices=5, economics=_economics(automation_potential=0.9, build_cost=20_000))

    assert easy.priority > hard.priority


def test_something_that_never_pays_back_is_not_what_you_do_first() -> None:
    never = _economics(automation_potential=0.01, build_cost=5_000_000, run_cost_ratio=2)
    assert never.payback_months is None

    scores = rank(voices=5, economics=never)

    assert scores.priority < rank(voices=5, economics=_economics()).priority


def test_the_two_scores_are_not_the_same_number_twice() -> None:
    big_and_hard = rank(
        voices=9, economics=_economics(people_affected=9, automation_potential=0.2)
    )

    assert big_and_hard.priority != big_and_hard.importance


def test_an_empty_room_does_not_divide_by_zero() -> None:
    scores = rank(voices=0, economics=_economics(people_affected=0, hours_each_per_week=0))

    assert 0 <= scores.priority <= 100
    assert 0 <= scores.importance <= 100


# --- the explainer ----------------------------------------------------------


def test_the_explainer_says_who_raised_it_and_what_it_costs() -> None:
    text = explain(title="Manual invoice matching", voices=5, economics=_economics())

    assert "5 people" in text
    assert "62,400" in text, "what it costs today, in words the room recognises"


def test_the_explainer_names_the_saving_and_the_payback() -> None:
    economics = _economics()

    text = explain(title="Manual invoice matching", voices=5, economics=economics)

    assert "37,440" in text, "the annual saving"
    assert "months" in text


def test_the_explainer_says_so_when_it_never_pays_back() -> None:
    """Rather than printing a payback of nine hundred months as if that were
    an answer."""
    never = _economics(automation_potential=0.01, build_cost=5_000_000, run_cost_ratio=2)

    text = explain(title="A bad idea", voices=5, economics=never)

    assert "not pay for itself" in text.lower()


def test_one_person_is_not_described_as_people() -> None:
    text = explain(title="Something niche", voices=1, economics=_economics(people_affected=1))

    assert "1 person" in text
    assert "1 people" not in text


def test_the_explainer_admits_what_it_rests_on() -> None:
    """It is arithmetic on assumptions, and the room is entitled to know."""
    text = explain(title="Manual invoice matching", voices=5, economics=_economics())

    assert "assumption" in text.lower()
