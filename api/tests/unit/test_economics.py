"""What an opportunity is worth.

The numbers a CXO makes a decision on. Every one of them is derived from
assumptions the room can see and argue with — a figure nobody can question is a
figure nobody believes.

The formula here is a PLACEHOLDER, and the tests are written against its shape
rather than its constants: how many people, how long it takes them, how much of
that a tool can absorb, what it costs to build and keep running. When the real
model replaces it, these tests should still describe what a saving means.
"""

import pytest

from app.services.economics import Assumptions, model


def base(**overrides) -> Assumptions:  # type: ignore[no-untyped-def]
    return Assumptions(
        **{
            "people_affected": 10,
            "hours_each_per_week": 4,
            "hourly_cost": 60,
            "automation_potential": 0.5,
            "build_cost": 50_000,
            "run_cost_ratio": 0.2,
            **overrides,
        }
    )


class TestWhatItCostsToday:
    def test_the_cost_of_doing_nothing_is_people_times_time_times_rate(self) -> None:
        # 10 people × 4h × 52 weeks × £60
        assert model(base()).cost_today == pytest.approx(124_800)

    def test_nobody_affected_costs_nothing(self) -> None:
        assert model(base(people_affected=0)).cost_today == 0

    def test_twice_the_people_is_twice_the_cost(self) -> None:
        assert model(base(people_affected=20)).cost_today == pytest.approx(
            model(base(people_affected=10)).cost_today * 2
        )


class TestWhatItCostsAfter:
    def test_automation_takes_a_share_of_the_work_not_all_of_it(self) -> None:
        result = model(base(automation_potential=0.5))

        assert result.cost_after == pytest.approx(result.cost_today * 0.5)

    def test_nothing_automated_changes_nothing(self) -> None:
        result = model(base(automation_potential=0))

        assert result.cost_after == result.cost_today
        assert result.annual_saving == 0

    def test_the_saving_is_the_difference(self) -> None:
        result = model(base())

        assert result.annual_saving == pytest.approx(result.cost_today - result.cost_after)


class TestWhatItCostsToHaveIt:
    def test_running_it_is_a_share_of_building_it_every_year(self) -> None:
        assert model(base(build_cost=50_000, run_cost_ratio=0.2)).run_cost_per_year == 10_000

    def test_year_one_carries_the_build_and_the_running(self) -> None:
        result = model(base())

        assert result.year_one_profit == pytest.approx(
            result.annual_saving - result.build_cost - result.run_cost_per_year
        )

    def test_later_years_carry_only_the_running(self) -> None:
        result = model(base())

        assert result.ongoing_annual_profit == pytest.approx(
            result.annual_saving - result.run_cost_per_year
        )


class TestWhenItPaysBack:
    def test_payback_is_the_build_over_what_it_returns_a_month(self) -> None:
        result = model(base())
        monthly = (result.annual_saving - result.run_cost_per_year) / 12

        assert result.payback_months == pytest.approx(result.build_cost / monthly, rel=0.01)

    def test_something_that_never_pays_back_says_so(self) -> None:
        """A payback of "infinity" is a number. None is the honest answer."""
        result = model(base(automation_potential=0.01, build_cost=500_000))

        assert result.payback_months is None

    def test_a_saving_swallowed_entirely_by_running_it_never_pays_back(self) -> None:
        result = model(base(automation_potential=0.05, build_cost=1_000_000, run_cost_ratio=1.0))

        assert result.payback_months is None
        assert result.ongoing_annual_profit < 0


class TestTheAssumptionsAreVisible:
    def test_every_input_comes_back_out_with_the_answer(self) -> None:
        """The room has to be able to argue with the inputs, not just the total."""
        assumptions = base()

        result = model(assumptions)

        assert result.assumptions == assumptions

    def test_it_says_it_is_a_placeholder(self) -> None:
        # Nobody should mistake this for a costed model.
        assert "placeholder" in model(base()).basis.lower()


class TestRefusingNonsense:
    @pytest.mark.parametrize("value", [-0.1, 1.1])
    def test_automation_outside_none_to_all_is_rejected(self, value: float) -> None:
        with pytest.raises(ValueError):
            model(base(automation_potential=value))

    @pytest.mark.parametrize(
        "field", ["people_affected", "hours_each_per_week", "hourly_cost", "build_cost"]
    )
    def test_a_negative_input_is_rejected(self, field: str) -> None:
        with pytest.raises(ValueError):
            model(base(**{field: -1}))
