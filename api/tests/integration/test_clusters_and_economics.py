"""The second half of a workshop.

The room says forty things. Those become a handful of themes, each theme gets
a number attached to it, and the room looks at a second website that lets them
press a theme and see what it costs today and what it would return.

This is the join between what people said and what a CXO signs off, so the
things worth asserting are the ones that would quietly corrupt a proposal: a
contribution counted twice, a theme whose numbers do not match its own stated
assumptions, a regroup that abandons contributions in an old theme.
"""

import pytest
from fastapi.testclient import TestClient

#: A brief the research agent has somewhere to start from — see services/brief.py.
BRIEF = (
    "Order to cash across the depot network: where invoice matching and "
    "customer ETA calls cost finance and operations staff the most time."
)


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
    client.put(f"{base}/focus", json={"focus": BRIEF}, headers=headers)
    client.post(f"{base}/research/start", headers=headers)
    client.post(f"{base}/experience/generate", headers=headers)
    client.post(f"{base}/live", headers=headers)
    return {"workspace": workspace, "workshop": workshop, "headers": headers, "base": base}


def _say(client: TestClient, room, text: str, who: str, category="pain_point") -> None:  # type: ignore[no-untyped-def]
    client.post(
        "/api/v1/join",
        json={"join_code": room["workshop"]["join_code"], "name": who, "email": f"{who}@h.com"},
    )
    client.post("/api/v1/pain-points", json={"text": text, "category": category})


def _a_room_that_has_spoken(client: TestClient, room) -> None:  # type: ignore[no-untyped-def]
    _say(client, room, "Invoice matching is manual every month", "ann")
    _say(client, room, "Manual invoice matching eats my week", "bob")
    _say(client, room, "We do invoice matching by hand", "cal")
    _say(client, room, "Depot handovers are re-keyed into three systems", "dee")
    _say(client, room, "Re-keying depot handovers wastes hours", "eve")
    _say(client, room, "Quotes go out two days late", "fay")


def _group(client: TestClient, room):  # type: ignore[no-untyped-def]
    return client.post(f"{room['base']}/cluster", headers=room["headers"])


def _themes(client: TestClient, room) -> list[dict]:  # type: ignore[no-untyped-def]
    return client.get(f"{room['base']}/opportunities", headers=room["headers"]).json()["data"]


# --- grouping ---------------------------------------------------------------


def test_the_room_is_grouped_into_themes(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    response = _group(client, room)

    assert response.status_code == 202
    themes = _themes(client, room)
    assert 1 < len(themes) < 6, f"six contributions, a handful of themes; got {len(themes)}"


def test_a_theme_counts_the_people_behind_it(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    _group(client, room)

    invoices = next(t for t in _themes(client, room) if "invoice" in t["title"].lower())
    assert invoices["voices"] == 3


def test_every_contribution_lands_in_exactly_one_theme(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    _group(client, room)

    themes = _themes(client, room)
    counted = sum(t["contribution_count"] for t in themes)
    assert counted == 6, "a contribution counted twice inflates the whole proposal"


def test_grouping_again_replaces_rather_than_accumulates(client: TestClient, room) -> None:
    """A facilitator regroups after more people speak. It must not double up."""
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    first = _themes(client, room)

    _group(client, room)

    second = _themes(client, room)
    assert sum(t["contribution_count"] for t in second) == 6
    assert len(second) == len(first)


def test_grouping_an_empty_room_is_refused_rather_than_producing_nothing(
    client: TestClient, room
) -> None:
    response = _group(client, room)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "nothing_to_group"


# --- the numbers ------------------------------------------------------------


def test_every_theme_arrives_with_economics(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    _group(client, room)

    for theme in _themes(client, room):
        assert theme["economics"] is not None
        assert theme["economics"]["cost_today"] > 0


def test_the_numbers_agree_with_their_own_assumptions(client: TestClient, room) -> None:
    """A figure that does not follow from the stated inputs is the fastest way
    to lose a room."""
    _a_room_that_has_spoken(client, room)
    _group(client, room)

    theme = _themes(client, room)[0]
    e = theme["economics"]
    a = e["assumptions"]

    expected = a["people_affected"] * a["hours_each_per_week"] * 52 * a["hourly_cost"]
    assert e["cost_today"] == pytest.approx(expected)
    assert e["annual_saving"] == pytest.approx(e["cost_today"] - e["cost_after"])


def test_a_louder_theme_is_worth_more(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)

    themes = _themes(client, room)
    loudest = max(themes, key=lambda t: t["voices"])
    quietest = min(themes, key=lambda t: t["voices"])

    assert loudest["economics"]["annual_saving"] > quietest["economics"]["annual_saving"]


def test_the_assumptions_travel_with_the_answer(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)

    e = _themes(client, room)[0]["economics"]

    assert set(e["assumptions"]) >= {
        "people_affected",
        "hours_each_per_week",
        "hourly_cost",
        "automation_potential",
        "build_cost",
        "run_cost_ratio",
    }
    assert "placeholder" in e["basis"].lower()


def test_a_facilitator_can_argue_with_an_assumption(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    theme = _themes(client, room)[0]
    before = theme["economics"]["annual_saving"]

    client.put(
        f"{room['base']}/opportunities/{theme['id']}/economics",
        json={"hourly_cost": 120},
        headers=room["headers"],
    )

    after = next(t for t in _themes(client, room) if t["id"] == theme["id"])
    assert after["economics"]["annual_saving"] == pytest.approx(before * 2)
    assert after["economics"]["source"] == "facilitator"


def test_an_impossible_assumption_is_refused(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    theme = _themes(client, room)[0]

    response = client.put(
        f"{room['base']}/opportunities/{theme['id']}/economics",
        json={"automation_potential": 3},
        headers=room["headers"],
    )

    assert response.status_code == 422


# --- the second website -----------------------------------------------------


def test_the_second_website_is_built_from_the_themes(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)

    response = client.post(f"{room['base']}/experience/opportunities", headers=room["headers"])

    assert response.status_code == 202
    versions = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"]
    assert versions[-1]["kind"] == "executive"


def test_it_cannot_be_built_before_the_room_is_grouped(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    response = client.post(f"{room['base']}/experience/opportunities", headers=room["headers"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "nothing_to_group"


def test_the_calculator_travels_inside_the_document(client: TestClient, room) -> None:
    """The document is sandboxed with connect-src 'none' — it cannot fetch the
    numbers, so they have to be baked in."""
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    client.post(f"{room['base']}/experience/opportunities", headers=room["headers"])

    versions = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"]
    html = client.get(
        f"{room['base']}/versions/{versions[-1]['id']}/html", headers=room["headers"]
    ).json()["data"]["html"]

    assert "invoice" in html.lower(), "the room's own words should be in it"
    assert "data-theme-id" in html, "each theme is selectable"
    assert "annual_saving" in html or "annualSaving" in html, "the numbers travel with it"


def test_the_room_sees_it_once_the_organizer_opens_it(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    client.post(f"{room['base']}/experience/opportunities", headers=room["headers"])
    versions = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"]
    client.post(f"{room['base']}/versions/{versions[-1]['id']}/enable", headers=room["headers"])

    client.put(f"{room['base']}/stage-gate", json={"gate": "allowed"}, headers=room["headers"])

    seen = client.get("/api/v1/session/content-url?stage=analysis").json()["data"]
    assert seen["kind"] == "executive"


def test_until_then_the_room_is_still_on_the_first_website(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    client.post(f"{room['base']}/experience/opportunities", headers=room["headers"])

    seen = client.get("/api/v1/session/content-url").json()["data"]

    assert seen["kind"] == "primary"
    assert seen["has_next"] is False, "nothing is published, so there is nothing to move to"


def test_before_anyone_scores_the_loudest_theme_leads(client: TestClient, room) -> None:
    """Alphabetical order says nothing. What most of the room raised does."""
    _a_room_that_has_spoken(client, room)

    _group(client, room)

    themes = _themes(client, room)
    assert [t["voices"] for t in themes] == sorted((t["voices"] for t in themes), reverse=True)


# --- the grouping agent's contract ------------------------------------------


def test_every_theme_is_ranked_by_priority_and_importance(client: TestClient, room) -> None:
    """Spec 8.2. The bar chart ranks on these, so they have to be there."""
    _a_room_that_has_spoken(client, room)

    _group(client, room)

    for theme in _themes(client, room):
        assert 0 <= theme["priority_score"] <= 100
        assert 0 <= theme["importance_score"] <= 100


def test_themes_arrive_ranked_rather_than_needing_sorting(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    _group(client, room)

    scores = [t["priority_score"] for t in _themes(client, room)]
    assert scores == sorted(scores, reverse=True)


def test_every_theme_carries_an_explainer(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    _group(client, room)

    for theme in _themes(client, room):
        assert theme["explainer"], "a bar with no explanation is a number nobody can use"
        assert "assumption" in theme["explainer"].lower()


def test_a_theme_can_be_traced_back_to_what_people_actually_said(
    client: TestClient, room
) -> None:
    """Spec 8.2 calls traceability a requirement. Without it a grouping cannot
    be disputed, and a proposal built on it cannot be defended."""
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    theme = _themes(client, room)[0]

    detail = client.get(
        f"{room['base']}/opportunities/{theme['id']}", headers=room["headers"]
    ).json()["data"]

    assert len(detail["member_submissions"]) == theme["contribution_count"]
    assert all(s["text"] for s in detail["member_submissions"])


def test_a_contribution_says_which_theme_took_it(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    themes = {t["id"] for t in _themes(client, room)}

    points = client.get(f"{room['base']}/pain-points", headers=room["headers"]).json()["data"]

    assert all(p["opportunity_id"] in themes for p in points)


def test_an_ungrouped_contribution_belongs_to_no_theme(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)

    points = client.get(f"{room['base']}/pain-points", headers=room["headers"]).json()["data"]

    assert all(p["opportunity_id"] is None for p in points)


def test_correcting_an_assumption_moves_the_scores_with_it(client: TestClient, room) -> None:
    """The scores are derived, not stored, so they cannot drift away from the
    numbers they claim to come from."""
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    theme = _themes(client, room)[0]
    before = theme["importance_score"]

    client.put(
        f"{room['base']}/opportunities/{theme['id']}/economics",
        json={"hourly_cost": 500},
        headers=room["headers"],
    )

    after = next(t for t in _themes(client, room) if t["id"] == theme["id"])
    assert after["importance_score"] > before


def test_a_theme_with_no_economics_is_not_ranked_at_all(client: TestClient, room) -> None:
    """A hand-added opportunity has no assumptions behind it. A score of zero
    would read as "we looked and it is worthless"."""
    created = client.post(
        f"{room['base']}/opportunities",
        json={"title": "Something the facilitator noticed"},
        headers=room["headers"],
    ).json()["data"]

    assert created["priority_score"] is None
    assert created["importance_score"] is None
    assert created["explainer"] is None


# --- the visualisation ------------------------------------------------------


def _analysis_html(client: TestClient, room) -> str:  # type: ignore[no-untyped-def]
    client.post(f"{room['base']}/experience/opportunities", headers=room["headers"])
    versions = client.get(f"{room['base']}/versions", headers=room["headers"]).json()["data"]
    executive = next(v for v in versions if v["kind"] == "executive")
    return client.get(
        f"{room['base']}/versions/{executive['id']}/html", headers=room["headers"]
    ).json()["data"]["html"]


def test_the_themes_are_drawn_as_a_ranked_chart(client: TestClient, room) -> None:
    """Spec 8.1 asks for the groups shown visually and ranked, not listed."""
    _a_room_that_has_spoken(client, room)
    _group(client, room)

    html = _analysis_html(client, room)

    assert 'role="img"' in html or "data-bar" in html, "the ranking has to be visible"
    assert "%" in html, "bars are sized, not just labelled"


def test_the_chart_carries_both_scores(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)

    html = _analysis_html(client, room)

    assert "Priority" in html
    assert "Importance" in html


def test_the_explainer_is_in_the_document(client: TestClient, room) -> None:
    """The calculator without the sentence is a number nobody can restate."""
    _a_room_that_has_spoken(client, room)
    _group(client, room)

    html = _analysis_html(client, room)

    assert "assumptions are the part worth arguing with" in html


def test_the_bars_are_ordered_by_priority(client: TestClient, room) -> None:
    _a_room_that_has_spoken(client, room)
    _group(client, room)
    themes = _themes(client, room)

    html = _analysis_html(client, room)

    positions = [html.index(t["title"][:30]) for t in themes]
    assert positions == sorted(positions), "the document disagrees with the ranking"


def test_a_contribution_cannot_break_out_of_the_document(client: TestClient, room) -> None:
    """Everything on this page came from a text box in a room. It is untrusted
    input that gets baked into a script tag."""
    _say(client, room, 'Reports </script><script>alert("x")</script> take days', "mal")
    _group(client, room)

    html = _analysis_html(client, room)

    assert "</script><script>alert" not in html
