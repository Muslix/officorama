"""Welche Rolle sitzt wo, und was steht auf ihrem Tisch?"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.domain.outfits import USUAL, Outfit, outfit_of
from officorama.buero.domain.places import Guest, SeatPlan, arranged, carried
from officorama.buero.domain.readings import Desk
from officorama.buero.domain.roles import ROLES, TEAM_ROLES
from tests.unit.offices import HOMES

GAME = ["Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester", "Prüfer"]
OWN = [f"Rolle {number}" for number in range(1, 12)]


def test_the_team_of_a_game_sits_as_it_always_did() -> None:
    assert arranged(GAME, {}).here == HOMES
    assert arranged(reversed(GAME), {}).here == HOMES
    assert arranged(GAME, {}).open == (Desk.FREE_1, Desk.FREE_2, Desk.FREE_3)


@pytest.mark.parametrize(("roles", "placed"), [(1, 1), (6, 6), (9, 9), (12, 9)])
def test_as_many_roles_as_there_are_desks_get_one_in_the_order_of_the_list(
    roles: int, placed: int
) -> None:
    team = ["Leitung", *OWN][:roles]
    plan = arranged(team, {})
    assert list(plan.here.items()) == list(zip(team[:placed], Desk, strict=False))
    assert len(plan.open) == 9 - placed + (0 if placed else 1)


def test_only_the_lead_sits_at_the_desk_of_the_lead() -> None:
    plan = arranged(OWN, {})
    assert (len(plan.here), Desk.LEAD in plan.here.values()) == (8, False)
    assert plan.of("Leitung") is Desk.LEAD
    assert arranged(["Ton"], {"Ton": Desk.LEAD}).here == {"Ton": Desk.GAME}


def test_a_role_more_or_less_moves_nobody_else() -> None:
    before = arranged(["Leitung", "Texte", "Ton"], {})
    more = arranged(["Leitung", "Bau", "Texte", "Ton"], before.kept)
    assert more.here == {**before.here, "Bau": Desk.INDUSTRY}
    less = arranged(["Leitung", "Ton"], more.kept)
    assert less.here == {"Leitung": Desk.LEAD, "Ton": before.here["Ton"]}
    # Wer wiederkommt, sitzt wie vorher, und bis dahin nimmt niemand ohne Not den Platz.
    other = arranged(["Leitung", "Ton", "Licht"], less.kept)
    assert other.here["Licht"] is Desk.PERFORMANCE
    assert arranged(["Leitung", "Bau", "Texte", "Ton", "Licht"], other.kept).here == {
        **more.here,
        "Licht": Desk.PERFORMANCE,
    }


def test_a_place_nobody_uses_goes_to_whoever_needs_it() -> None:
    full = arranged(["Leitung", *OWN[:8]], {})
    changed = arranged(["Leitung", *OWN[1:8], "Neu"], full.kept)
    assert changed.here["Neu"] is full.here[OWN[0]]
    assert OWN[0] not in changed.kept


def test_whoever_already_sat_there_with_this_role_brings_the_desk_along() -> None:
    here = Guest("a", "Ton", Desk.FREE_2, "Ton")
    moved = Guest("b", "Licht", Desk.FREE_3, None)
    plan = arranged(["Leitung", "Ton", "Licht"], {}, [here, moved], {Desk.FREE_2, Desk.GAME})
    assert plan.here == {"Leitung": Desk.LEAD, "Ton": Desk.FREE_2, "Licht": Desk.ART}


def test_a_new_role_waits_for_no_desk_and_takes_a_busy_one_only_at_the_end() -> None:
    busy = set(Desk) - {Desk.FREE_3}
    assert arranged(["Ton"], {}, (), busy).here == {"Ton": Desk.FREE_3}
    assert arranged(["Ton"], {}, (), set(Desk)).here == {"Ton": Desk.GAME}


def test_a_file_with_two_at_one_desk_does_no_harm() -> None:
    plan = arranged(["Ton", "Licht"], {"Ton": Desk.ART, "Licht": Desk.ART})
    assert plan.here == {"Ton": Desk.ART, "Licht": Desk.GAME}


_NAMES = st.sampled_from([*ROLES, *TEAM_ROLES, *OWN])


@given(st.lists(_NAMES, max_size=12), st.dictionaries(_NAMES, st.sampled_from(Desk)))
def test_every_plan_is_sound_and_the_same_after_a_restart(
    roles: list[str], kept: dict[str, Desk]
) -> None:
    plan = arranged(roles, kept)
    desks = list(plan.kept.values())
    assert len(set(plan.here.values())) == len(plan.here)
    assert set(plan.here.values()).isdisjoint(plan.former.values())
    assert set(plan.here) <= set(roles) - {"Prüfer"}
    assert len(plan.here) >= min(8, len(set(roles) - {"Prüfer", "Leitung"}))
    assert set(plan.open) == set(Desk) - set(plan.here.values()) - {Desk.LEAD}
    assert all((desk is Desk.LEAD) == (role == "Leitung") for role, desk in plan.here.items())
    again = arranged(roles, plan.kept)
    assert (again.here, again.open) == (plan.here, plan.open), desks


@given(
    st.lists(_NAMES, max_size=12),
    st.lists(_NAMES, max_size=6),
    st.lists(st.sampled_from(Desk), max_size=9),
)
def test_while_the_team_is_unknown_its_desks_stay_its_own(
    team: list[str], brought: list[str], busy: list[Desk]
) -> None:
    before = arranged(team, {})
    gap = arranged(brought, before.kept, (), busy, held=True)
    others = {role: desk for role, desk in before.kept.items() if role not in brought}
    assert set(others.values()).isdisjoint({*gap.here.values(), *gap.open})
    assert before.here.items() <= {**gap.kept}.items()
    assert arranged(team, before.kept).here == before.here


def test_two_offices_have_nothing_to_do_with_each_other() -> None:
    game, site = arranged(GAME, {}), arranged(["Leitung", *TEAM_ROLES], {})
    assert game.here == HOMES
    assert site.here == {
        "Leitung": Desk.LEAD,
        "Programmierung": Desk.GAME,
        "Gestaltung": Desk.ART,
        "Test": Desk.INDUSTRY,
    }


def test_every_role_the_office_knows_has_something_on_its_desk() -> None:
    assert {role for role in (*ROLES, *TEAM_ROLES) if role not in USUAL} == set()
    assert [role for role, outfit in USUAL.items() if outfit is None] == ["Prüfer", "Examiner"]
    assert outfit_of("Test", {}) is outfit_of("Tester", {}) is Outfit.TESTER


def test_only_a_role_of_its_own_can_choose() -> None:
    chosen = {"Bau": Outfit.TEXTS, "Spiel": Outfit.TEXTS, "Prüfer": Outfit.TEXTS}
    assert outfit_of("Bau", chosen) is Outfit.TEXTS
    assert outfit_of("Spiel", chosen) is Outfit.GAME
    assert outfit_of("Prüfer", chosen) is None
    assert outfit_of("Halle", chosen) is None


def test_an_empty_office_has_every_desk_but_that_of_the_lead_for_guests() -> None:
    assert SeatPlan().open[0] is Desk.FREE_1
    assert len(SeatPlan().open) == 8


def test_a_renamed_role_takes_its_place_along() -> None:
    kept = {"Bau": Desk.FREE_1, "Leitung": Desk.LEAD, "Spiel": Desk.GAME, "Ton": Desk.ART}
    names = {"Leitung": "Leitung", "Bau": "Bau", "Spiel": "Bau", "Ton": "Ton"}
    # „Bau“ gab es vor langer Zeit schon einmal. Es zählt, wo „Spiel“ eben noch saß.
    assert carried(kept, names, {"Leitung", "Spiel", "Ton"}) == {
        "Leitung": Desk.LEAD, "Ton": Desk.ART, "Bau": Desk.GAME,
    }  # fmt: skip
    # Gab es beide zugleich, geht „Spiel“ in „Bau“ auf, und wer dort sitzt, bleibt.
    assert carried(kept, names, {"Leitung", "Spiel", "Bau"}) == {
        "Bau": Desk.FREE_1, "Leitung": Desk.LEAD, "Ton": Desk.ART,
    }  # fmt: skip
