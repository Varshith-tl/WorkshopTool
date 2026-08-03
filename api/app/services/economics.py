"""What an opportunity is worth, and why.

    # ponytail: the constants and the shape of this model are a PLACEHOLDER.
    # It is arithmetic on stated assumptions, not a costing. The upgrade
    # trigger is the economics agent, which should replace `default_assumptions`
    # with something derived from the customer's own numbers — the formula
    # below can stay, because what a saving MEANS does not change.

Two rules the real model should keep.

Every figure is derived from an assumption that travels with it. A CXO's first
question is "where does 60% come from", and a model that cannot answer that is
a slide, not a case. `Economics.assumptions` is returned alongside every result
so the room can argue with the inputs rather than the total.

Nothing is rounded on the way through. Rounding is a presentation decision and
belongs at the edge, where it can be done once.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12


@dataclass(frozen=True)
class Assumptions:
    """Everything the number rests on. All of it is visible to the room."""

    people_affected: int
    hours_each_per_week: float
    hourly_cost: float
    #: How much of that time a tool could plausibly absorb. 0 to 1.
    automation_potential: float
    build_cost: float
    #: Yearly running cost as a share of the build. Hosting, drift, the person
    #: who owns it.
    run_cost_ratio: float

    def validated(self) -> Assumptions:
        if not 0 <= self.automation_potential <= 1:
            raise ValueError("automation_potential is a share between 0 and 1")
        for name in ("people_affected", "hours_each_per_week", "hourly_cost", "build_cost"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.run_cost_ratio < 0:
            raise ValueError("run_cost_ratio cannot be negative")
        return self


@dataclass(frozen=True)
class Economics:
    assumptions: Assumptions
    cost_today: float
    cost_after: float
    annual_saving: float
    build_cost: float
    run_cost_per_year: float
    year_one_profit: float
    ongoing_annual_profit: float
    #: None when it never pays back, which is a real answer and not an error.
    payback_months: float | None
    basis: str


BASIS = (
    "Placeholder model. Hours × people × rate gives what the work costs today; "
    "automation potential is the share a tool could absorb; build and running "
    "costs are estimates. Every figure is arithmetic on the assumptions shown."
)


def model(assumptions: Assumptions) -> Economics:
    a = assumptions.validated()

    cost_today = a.people_affected * a.hours_each_per_week * WEEKS_PER_YEAR * a.hourly_cost
    cost_after = cost_today * (1 - a.automation_potential)
    annual_saving = cost_today - cost_after
    run_cost_per_year = a.build_cost * a.run_cost_ratio

    ongoing = annual_saving - run_cost_per_year
    monthly_return = ongoing / MONTHS_PER_YEAR
    # A build that returns nothing per month never pays for itself. Reporting a
    # very large number of months would imply it eventually does.
    payback = a.build_cost / monthly_return if monthly_return > 0 else None

    return Economics(
        assumptions=a,
        cost_today=cost_today,
        cost_after=cost_after,
        annual_saving=annual_saving,
        build_cost=a.build_cost,
        run_cost_per_year=run_cost_per_year,
        year_one_profit=annual_saving - a.build_cost - run_cost_per_year,
        ongoing_annual_profit=ongoing,
        payback_months=payback,
        basis=BASIS,
    )


# --- where the first guess comes from ----------------------------------------

#: How much of the work each kind of contribution suggests a tool could absorb.
#: Someone describing a repetitive task is describing something more automatable
#: than someone describing a departmental problem.
AUTOMATION_BY_CATEGORY = {
    "manual_process": 0.65,
    "repetitive_work": 0.75,
    "pain_point": 0.45,
    "department_challenge": 0.35,
    "ai_opportunity": 0.55,
}

#: Build cost by how many distinct people raised it — a proxy for how much
#: surface area the thing has, until the economics agent knows better.
def _build_cost(voices: int) -> float:
    if voices <= 2:
        return 25_000
    if voices <= 5:
        return 60_000
    return 120_000


def default_assumptions(
    *, voices: int, categories: list[str], hours_each_per_week: float = 4, hourly_cost: float = 60
) -> Assumptions:
    """A first guess from what the room actually said.

    `voices` is the number of distinct people who raised it, not the number of
    contributions — one person saying the same thing three times is one person
    with a problem, not three.
    """
    shares = [AUTOMATION_BY_CATEGORY.get(c, 0.45) for c in categories] or [0.45]
    return Assumptions(
        people_affected=max(voices, 1),
        hours_each_per_week=hours_each_per_week,
        hourly_cost=hourly_cost,
        automation_potential=sum(shares) / len(shares),
        build_cost=_build_cost(voices),
        run_cost_ratio=0.2,
    )


def with_overrides(assumptions: Assumptions, **overrides: float) -> Assumptions:
    """The facilitator's corrections, applied to the guess."""
    clean = {k: v for k, v in overrides.items() if v is not None}
    return replace(assumptions, **clean).validated()  # type: ignore[arg-type]
