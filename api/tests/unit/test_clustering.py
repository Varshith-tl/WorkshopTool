"""Turning forty contributions into eight themes.

    # ponytail: this grouping is a PLACEHOLDER — shared significant words. It
    # cannot tell that "chasing PO approvals" and "waiting
    # on sign-off" are the same thing, which is exactly what the clustering
    # agent is for. The upgrade trigger is that agent existing; the shape of
    # what it returns should not change.

What it MUST get right regardless of how the grouping is done, because the
economics hang off it: a theme counts distinct people, not contributions. One
person saying the same thing three times is one person with a problem.
"""

from app.services.clustering import Contribution, group


def c(text: str, category: str = "pain_point", who: str = "p1") -> Contribution:
    return Contribution(id=text, text=text, category=category, participant_id=who)


class TestFindingThemes:
    def test_nothing_in_nothing_out(self) -> None:
        assert group([]) == []

    def test_one_contribution_is_its_own_theme(self) -> None:
        themes = group([c("Month-end close takes nine days")])

        assert len(themes) == 1
        assert themes[0].contributions == ["Month-end close takes nine days"]

    def test_contributions_sharing_their_substance_land_together(self) -> None:
        themes = group(
            [
                c("Invoice matching is manual", who="a"),
                c("Manual invoice matching every week", who="b"),
            ]
        )

        assert len(themes) == 1

    def test_contributions_about_different_things_stay_apart(self) -> None:
        themes = group(
            [
                c("Invoice matching is manual", who="a"),
                c("Depot handovers are re-keyed", who="b"),
            ]
        )

        assert len(themes) == 2

    def test_the_category_someone_picked_does_not_split_a_theme(self) -> None:
        """Two people describing one problem often label it differently.

        Letting that split a theme would halve the voices behind it, and voices
        is what every figure in the economics is multiplied by. The labels are
        kept and averaged rather than used to partition.
        """
        themes = group(
            [
                c("Invoice matching", category="repetitive_work", who="a"),
                c("Invoice matching", category="department_challenge", who="b"),
            ]
        )

        assert len(themes) == 1
        assert themes[0].voices == 2

    def test_common_words_alone_do_not_make_a_theme(self) -> None:
        # "takes too long" is in half the room's answers and means nothing.
        themes = group(
            [
                c("The month end takes too long", who="a"),
                c("The onboarding takes too long", who="b"),
            ]
        )

        assert len(themes) == 2


class TestCountingPeopleNotContributions:
    def test_a_theme_counts_the_people_who_raised_it(self) -> None:
        themes = group(
            [
                c("Invoice matching is manual", who="a"),
                c("Invoice matching is manual work", who="b"),
                c("Manual invoice matching", who="c"),
            ]
        )

        assert themes[0].voices == 3

    def test_one_person_repeating_themselves_is_one_voice(self) -> None:
        # This is what the economics multiply by. Getting it wrong inflates
        # every number in the proposal.
        themes = group(
            [
                c("Invoice matching is manual", who="a"),
                c("Invoice matching manual again", who="a"),
                c("Manual invoice matching still", who="a"),
            ]
        )

        assert themes[0].voices == 1
        assert len(themes[0].contributions) == 3


class TestWhatComesBack:
    def test_the_loudest_theme_comes_first(self) -> None:
        themes = group(
            [
                c("Quotes take two days", who="a"),
                c("Invoice matching is manual", who="b"),
                c("Manual invoice matching", who="c"),
                c("Invoice matching done manually", who="d"),
            ]
        )

        assert themes[0].voices == 3
        assert themes[0].voices >= themes[-1].voices

    def test_a_theme_is_named_after_what_the_room_said(self) -> None:
        themes = group([c("Month-end close takes nine days and three spreadsheets", who="a")])

        assert themes[0].title
        assert len(themes[0].title) <= 80

    def test_a_theme_keeps_the_categories_it_was_built_from(self) -> None:
        themes = group(
            [
                c("Invoice matching manual", category="manual_process", who="a"),
                c("Manual invoice matching", category="repetitive_work", who="b"),
            ]
        )

        assert set(themes[0].categories) == {"manual_process", "repetitive_work"}

    def test_every_contribution_ends_up_in_exactly_one_theme(self) -> None:
        contributions = [
            c("Invoice matching is manual", who="a"),
            c("Manual invoice matching", who="b"),
            c("Depot handovers are re-keyed", who="c"),
            c("Quotes take two days", who="d"),
        ]

        themes = group(contributions)

        placed = [id for theme in themes for id in theme.contributions]
        assert sorted(placed) == sorted(x.id for x in contributions)
