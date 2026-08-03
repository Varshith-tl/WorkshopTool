"""Turning a stored opportunity into the numbers a CXO reads.

Only assumptions are stored. Everything else is derived here, every time it is
asked for — which is what makes it impossible for a figure to disagree with the
assumption it was supposedly calculated from.
"""

from __future__ import annotations

from typing import Any

from app.models import EconomicsModel, Opportunity
from app.services.economics import Assumptions, Economics, model


def assumptions_of(stored: EconomicsModel) -> Assumptions:
    return Assumptions(
        people_affected=stored.people_affected,
        hours_each_per_week=stored.hours_each_per_week,
        hourly_cost=stored.hourly_cost,
        automation_potential=stored.automation_potential,
        build_cost=stored.build_cost,
        run_cost_ratio=stored.run_cost_ratio,
    )


def economics_for(opportunity: Opportunity) -> Economics | None:
    stored = opportunity.economics
    return model(assumptions_of(stored)) if stored else None


def economics_payload(opportunity: Opportunity) -> dict[str, Any] | None:
    """What the API hands back. Assumptions travel with the answer, always."""
    stored = opportunity.economics
    if stored is None:
        return None
    result = model(assumptions_of(stored))
    return {
        "cost_today": result.cost_today,
        "cost_after": result.cost_after,
        "annual_saving": result.annual_saving,
        "build_cost": result.build_cost,
        "run_cost_per_year": result.run_cost_per_year,
        "year_one_profit": result.year_one_profit,
        "ongoing_annual_profit": result.ongoing_annual_profit,
        "payback_months": result.payback_months,
        "basis": result.basis,
        "source": stored.source,
        "assumptions": {
            "people_affected": result.assumptions.people_affected,
            "hours_each_per_week": result.assumptions.hours_each_per_week,
            "hourly_cost": result.assumptions.hourly_cost,
            "automation_potential": result.assumptions.automation_potential,
            "build_cost": result.assumptions.build_cost,
            "run_cost_ratio": result.assumptions.run_cost_ratio,
        },
    }
