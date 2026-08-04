"""How much a theme matters, what to do about it first, and why.

    # ponytail: the weights and the cut-offs here are a PLACEHOLDER, in the
    # same sense as services/economics.py. The upgrade trigger is the grouping
    # agent — the spec has it return priority_score, importance_score and an
    # explainer per group. `Ranking` and `explain` are the shapes it should
    # produce, so the visualisation and the proposal keep working unchanged.

Two scores rather than one, because the room asks two different questions.

**Importance** is how much this matters: how much of the room raised it, and
what it costs them as things stand. **Priority** is what to do first, which is
importance tempered by whether the thing could plausibly be built — a large
problem that no tool can touch is important and not urgent, and a ranking that
cannot express that is a ranking by voice count with extra steps.

Both are absolute rather than relative to the other themes. A score that moves
because a different theme was added is a score nobody can be held to, and the
facilitator would be explaining the arithmetic instead of the finding.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.economics import Economics

#: Voices at which a theme counts as "the whole room". Past this it cannot get
#: any louder — the difference between twelve people and fourteen is noise.
FULL_ROOM = 10

#: Annual saving at which a theme counts as fully material to a CXO. A larger
#: one is not twice as important; it is already the biggest thing on the page.
MATERIAL_SAVING = 250_000.0

#: Payback at or under this is as good as immediate; past the second, the
#: business case stops being about this financial year.
FAST_PAYBACK_MONTHS = 6.0
SLOW_PAYBACK_MONTHS = 36.0

#: Importance is the larger part of priority — what to do first is mostly a
#: question of what matters, and only partly one of what is easy.
IMPORTANCE_WEIGHT = 0.65
EASE_WEIGHT = 0.35


@dataclass(frozen=True)
class Ranking:
    """Both scores, 0 to 100, and the parts they were built from."""

    priority: float
    importance: float
    reach: float
    materiality: float
    ease: float


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _payback_factor(payback_months: float | None) -> float:
    """1 when it pays back at once, 0 when it never does."""
    if payback_months is None:
        return 0.0
    if payback_months <= FAST_PAYBACK_MONTHS:
        return 1.0
    if payback_months >= SLOW_PAYBACK_MONTHS:
        return 0.0
    span = SLOW_PAYBACK_MONTHS - FAST_PAYBACK_MONTHS
    return (SLOW_PAYBACK_MONTHS - payback_months) / span


def rank(*, voices: int, economics: Economics) -> Ranking:
    """Score one theme.

    `voices` is distinct people, not contributions — the same rule the whole
    model rests on. One person repeating themselves is not a louder problem.
    """
    reach = _clamp(voices / FULL_ROOM)
    materiality = _clamp(economics.annual_saving / MATERIAL_SAVING)
    importance = _clamp(0.5 * reach + 0.5 * materiality)

    # Could it actually be built, and would it pay for itself in a timeframe
    # anyone in the room will still be accountable for?
    ease = _clamp(
        0.5 * _clamp(economics.assumptions.automation_potential)
        + 0.5 * _payback_factor(economics.payback_months)
    )

    priority = _clamp(IMPORTANCE_WEIGHT * importance + EASE_WEIGHT * ease)

    return Ranking(
        priority=round(priority * 100, 1),
        importance=round(importance * 100, 1),
        reach=round(reach, 3),
        materiality=round(materiality, 3),
        ease=round(ease, 3),
    )


def _money(amount: float) -> str:
    return f"£{amount:,.0f}"


def explain(*, title: str, voices: int, economics: Economics) -> str:
    """The paragraph a facilitator would say out loud, standing next to the bar.

    Written as prose rather than a list of figures because it is read aloud in
    a room, and because a number nobody can restate in a sentence does not
    survive the meeting it was shown in.
    """
    people = f"{voices} {'person' if voices == 1 else 'people'}"
    absorbed = round(economics.assumptions.automation_potential * 100)

    lines = [
        f"{people} in this room described {title.rstrip('.').lower()}.",
        f"As it stands that work costs about {_money(economics.cost_today)} a year.",
        f"A tool absorbing {absorbed}% of it would save "
        f"{_money(economics.annual_saving)} a year.",
        f"Building it is estimated at {_money(economics.build_cost)}, with "
        f"{_money(economics.run_cost_per_year)} a year to run,",
    ]

    if economics.payback_months is None:
        lines.append(
            "which means on these numbers it does not pay for itself — the case "
            "has to be made on something other than cost."
        )
    else:
        months = int(economics.payback_months) + (
            1 if economics.payback_months % 1 else 0
        )
        lines.append(
            f"so it pays for itself in about {months} month{'' if months == 1 else 's'} "
            f"and returns {_money(economics.ongoing_annual_profit)} a year after that."
        )

    lines.append(
        "Every figure here is arithmetic on the assumptions shown, and the "
        "assumptions are the part worth arguing with."
    )
    return " ".join(lines)
