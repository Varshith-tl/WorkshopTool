"""The stage-two document, as markup.

The chart is the one thing this page has to do, and it failed silently: the
bar track is a <span> inside a button, spans are inline, and height does not
apply to an inline box. Every bar measured 0x0. The data was right, the
aria-labels were right, and the page looked like a plain list.

A browser is the only place that would catch it by measurement, so what is
asserted here is the rule that makes it impossible: the track is not inline.
"""

import re

from app.services.economics import Assumptions, model
from app.services.opportunity_site import opportunity_site


def _theme(title: str, importance: float, priority: float, voices: int = 3) -> dict:
    return {
        "id": f"id-{title[:4]}",
        "title": title,
        "voices": voices,
        "priority": priority,
        "importance": importance,
        "explainer": "Someone said something.",
        "contributions": ["a contribution"],
        "economics": model(
            Assumptions(
                people_affected=3,
                hours_each_per_week=4,
                hourly_cost=60,
                automation_potential=0.6,
                build_cost=60_000,
                run_cost_ratio=0.2,
            )
        ),
    }


def test_the_bar_track_is_a_block_or_it_has_no_height() -> None:
    html = opportunity_site("Acme", [_theme("Invoices", 80, 70)])

    track = re.search(r"\.track\s*\{([^}]*)\}", html)
    assert track, "no .track rule at all"
    assert "display:block" in track.group(1).replace(" ", ""), (
        "an inline span cannot have a height — the bars render 0px tall"
    )


def test_bars_are_proportional_to_importance() -> None:
    html = opportunity_site("Acme", [_theme("Big", 80, 70), _theme("Small", 20, 40)])

    widths = re.findall(r'class="fill" style="width:([\d.]+)%', html)

    assert widths == ["100.0", "25.0"], f"got {widths}"


def test_a_single_theme_fills_the_chart() -> None:
    html = opportunity_site("Acme", [_theme("Only one", 12, 12)])

    assert 'class="fill" style="width:100.0%' in html


def test_a_theme_with_no_importance_does_not_break_the_chart() -> None:
    html = opportunity_site("Acme", [_theme("Zero", 0, 0)])

    assert 'class="fill" style="width:0.0%' in html
