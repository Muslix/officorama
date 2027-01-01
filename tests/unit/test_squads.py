"""Feste Teams: was sich speichern lässt und was sie voraussichtlich brauchen."""

from dataclasses import replace

import pytest

from officorama.buero.domain.needs import Needs, needs_of
from officorama.buero.domain.squads import (
    LONGEST_NAME,
    LONGEST_TASK,
    MOST_SQUADS,
    Squad,
    SquadMember,
    SquadRefusedError,
    checked,
    found,
    kept,
    preferred,
    readable,
    with_names,
    without,
)
from officorama.team.domain.founding import MOST_ROLES
from officorama.verlauf.domain.recording import Footprint

LEAD, GAME, ART = SquadMember("Leitung"), SquadMember("Spiel", resume=True), SquadMember("Grafik")
ALL, FEW = Squad("Alle", (LEAD, GAME, ART)), Squad("Nur Grafik", (ART,))


def test_a_squad_is_kept_tidy() -> None:
    messy = Squad(
        "  Alle\n zusammen ", (SquadMember("Spiel", task="  Bau den Kran\nund teste \n"),)
    )
    assert checked(messy) == Squad(
        "Alle zusammen", (SquadMember("Spiel", task="Bau den Kran\nund teste"),)
    )


@pytest.mark.parametrize(
    ("squad", "why"),
    [
        (Squad(" \n", (LEAD,)), "squad.no_name"),
        (Squad("x" * (LONGEST_NAME + 1), (LEAD,)), "squad.name_too_long"),
        (Squad("Alle", ()), "squad.empty"),
        (
            Squad("Alle", tuple(SquadMember(f"Rolle {n}") for n in range(MOST_ROLES + 1))),
            "squad.too_many_members",
        ),
        (Squad("Alle", (GAME, SquadMember("spiel"))), "squad.role_twice"),
        (Squad("Alle", (SquadMember('Ton" & calc'),)), "squad.no_such_role"),
        (
            Squad("Alle", (SquadMember("Spiel", task="x" * (LONGEST_TASK + 1)),)),
            "squad.task_too_long",
        ),
    ],
)
def test_what_cannot_be_a_squad_says_why(squad: Squad, why: str) -> None:
    with pytest.raises(SquadRefusedError) as error:
        checked(squad)
    assert error.value.why.key == why


def test_squads_are_added_changed_preferred_and_removed() -> None:
    both = kept(kept((), ALL), FEW)
    assert both == (ALL, FEW)
    changed = replace(FEW, name="Bilder", members=(ART, GAME))
    assert kept(both, changed, "Nur Grafik") == (ALL, changed)
    # Nur die Schreibweise zu ändern, geht auch.
    assert kept(both, replace(ALL, name="ALLE"), "Alle")[0].name == "ALLE"
    assert preferred(both, "Nur Grafik") == (FEW, ALL)
    assert without(both, "Alle") == (FEW,)
    assert without(both, "Fremd") == both


def test_two_squads_never_share_a_name_and_there_is_an_end() -> None:
    def refused(squad: Squad, before: str | None = None) -> str:
        with pytest.raises(SquadRefusedError) as error:
            kept(squads, squad, before)
        return error.value.why.key

    squads = (ALL, FEW)
    assert refused(replace(FEW, name="alle")) == "squad.exists"
    assert refused(replace(FEW, name="Alle"), "Nur Grafik") == "squad.exists"
    assert refused(replace(FEW, name="Neu"), "Gelöscht") == "squad.unknown"
    squads = tuple(replace(FEW, name=f"Team {n}") for n in range(MOST_SQUADS))
    assert refused(ALL) == "squad.too_many"
    with pytest.raises(SquadRefusedError):
        found(squads, "Alle")


def test_members_follow_their_roles_to_new_names() -> None:
    names = {"Spiel": "Bau", "Grafik": "Bilder"}
    [squad] = with_names((ALL,), lambda role: names.get(role, role))
    assert squad.members == (LEAD, replace(GAME, role="Bau"), replace(ART, role="Bilder"))
    # Aus zweien ist eine geworden: Sie käme sonst doppelt.
    [squad] = with_names((ALL,), lambda role: "Spiel" if role == "Grafik" else role)
    assert squad.members == (LEAD, GAME)


def test_from_a_file_only_what_is_a_squad_counts() -> None:
    assert readable([ALL, Squad("Leer", ()), replace(FEW, name="alle"), FEW]) == (ALL, FEW)


def test_what_a_role_needs_is_the_mean_weighted_by_time() -> None:
    footprints = [
        Footprint("p1", 300, 400),
        Footprint("p2", 100, 800),
        Footprint("p3", 100, 1000),
        Footprint("fremd", 500, 200),
    ]
    roles = {"p1": "Spiel", "p2": "Spiel", "p3": "Grafik", "fremd": None}
    assert needs_of(footprints, roles) == Needs({"Spiel": 500, "Grafik": 1000}, 400)
    assert needs_of([], roles) == Needs({}, None)
