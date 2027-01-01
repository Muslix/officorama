"""Wie alt eine Übergabe ist. Karte und Ampel sagen dazu immer dasselbe."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import Handed, Held
from officorama.board.domain.tally import EMPTY, Tally
from officorama.buero.domain.handovers import Handover, HandoverStand
from officorama.buero.domain.readings import Checkout, Checkouts, Condition, Office, Person
from officorama.buero.domain.state import Readings, State, assemble
from officorama.git.domain.repository import Commit, Repository
from officorama.team.domain.team import Role, Team
from tests.unit.language import german
from tests.unit.offices import NOON, person

HARBOUR = Office("hafen", "Hafen", "D:\\Hafen")
TEAM = Team(roles=(Role("Spiel", "spiel"), Role("Grafik", "grafik")))
FREE = Condition.FREE
GAME = person("spiel", name="Kräne", role="Spiel", condition=FREE)
ART = person("grafik", name="Bilder", role="Grafik", condition=FREE)
MISSING = "keine Übergabe geschrieben."
NONE_YET = HandoverStand.NONE


def commit(minute: int, *docs: str) -> Commit:
    return Commit(str(minute), NOON - timedelta(minutes=minute), f"Commit {minute}", docs)


def at_board(*handed: tuple[Actor, int], held: tuple[Held, ...] = ()) -> Tally:
    """Je Übergabe, wer sie schrieb und vor wie vielen Minuten."""
    entries = tuple(Handed(who, NOON - timedelta(minutes=minute)) for who, minute in handed)
    return Tally(0, {}, 0, 1, held, entries)


def written(minute: int, commits_since: int = 0) -> Handover:
    return Handover(HandoverStand.WRITTEN, NOON - timedelta(minutes=minute), commits_since)


def shown(
    people: tuple[Person, ...],
    checkouts: Checkouts,
    team: Team | None = TEAM,
    board: Tally | None = None,
) -> State:
    teams = {"hafen": team} if team else {}
    boards = {"hafen": board} if board else {}
    readings = Readings(
        offices=(HARBOUR,), people=people, teams=teams, checkouts=checkouts, boards=boards
    )
    return assemble(NOON, readings, ())


def with_commits(
    *commits: Commit,
    makers: Mapping[str, tuple[str, ...]] | None = None,
    people: tuple[Person, ...] = (GAME, ART),
    board: Tally | None = None,
) -> State:
    return shown(people, on_git(*commits, makers=makers), board=board)


def handovers(state: State) -> dict[str, Handover | None]:
    return {member.person.id: member.handover for member in state.offices[0].members}


KRANE, BILDER = Actor("spiel", "Kräne", "Spiel"), Actor("grafik", "Bilder", "Grafik")


def missing(state: State) -> list[str | None]:
    """Bei wem die Ampel auf eine Übergabe wartet."""
    return [row.person for row in state.closing.obstacles if german(row.reason).endswith(MISSING)]


def test_a_handover_is_as_old_as_its_entry_on_the_board() -> None:
    state = with_commits(
        commit(1, "AUFGABEN.md"),  # Was dem Team gehört, macht keine Übergabe alt.
        commit(12, "spiel/KRAN.md"),
        commit(30, "spiel/KRAN.md"),
        board=at_board((KRANE, 50), (KRANE, 12)),
    )
    assert handovers(state)["spiel"] == written(12)
    assert missing(state) == []


def test_it_counts_what_the_role_committed_since() -> None:
    state = with_commits(
        commit(2, "spiel/KRAN.md"),
        commit(5),
        makers={"5": ("spiel",)},
        board=at_board((BILDER, 4), (KRANE, 180)),
    )
    assert handovers(state) == {"spiel": written(180, 2), "grafik": written(4)}
    assert missing(state) == ["spiel"]


def test_without_any_handover_every_commit_we_know_counts() -> None:
    state = with_commits(commit(2, "spiel/KRAN.md"))
    assert handovers(state) == {
        "spiel": Handover(NONE_YET, commits_since=1),
        "grafik": Handover(NONE_YET, commits_since=0),
    }
    # Wer nichts committet hat, schuldet auch nichts.
    assert missing(state) == ["spiel"]


def test_the_old_file_of_a_role_is_a_change_like_any_other() -> None:
    state = with_commits(commit(2, "spiel/UEBERGABE.md"), board=at_board((KRANE, 9)))
    assert (handovers(state)["spiel"], missing(state)) == (written(9, 1), ["spiel"])


def test_the_same_counts_in_an_office_without_a_card() -> None:
    assert missing(with_commits(commit(2, "spiel/KRAN.md"), board=EMPTY)) == ["spiel"]
    board = replace(EMPTY, handed=at_board((KRANE, 1)).handed)
    state = with_commits(commit(2, "spiel/KRAN.md"), board=board)
    assert (handovers(state)["spiel"], missing(state)) == (written(1), [])


def test_a_commit_taken_over_into_another_branch_counts_once() -> None:
    original = commit(3, "spiel/KRAN.md")
    state = with_commits(replace(original, id="kopie"), original)
    assert handovers(state)["spiel"] == Handover(NONE_YET, commits_since=1)


def test_whoever_shares_a_role_shares_its_handover() -> None:
    second = replace(GAME, id="spiel2", name="Schiffe")
    state = with_commits(commit(2), makers={"2": ("spiel",)}, people=(GAME, second))
    assert handovers(state) == dict.fromkeys(("spiel", "spiel2"), Handover(NONE_YET, None, 1))
    assert missing(state) == ["spiel"]


def test_without_a_role_nobody_owes_one() -> None:
    assert handovers(with_commits(commit(2), makers={"2": ("neu",)}, people=(person("neu"),))) == {
        "neu": Handover(HandoverStand.NO_ROLE)
    }


def test_before_the_board_was_read_we_do_not_know() -> None:
    readings = Readings(
        offices=(HARBOUR,),
        people=(GAME,),
        teams={"hafen": TEAM},
        checkouts=on_git(commit(2, "spiel/KRAN.md")),
        boards=None,
    )
    state = assemble(NOON, readings, ())
    assert (handovers(state), missing(state)) == ({"spiel": Handover(HandoverStand.UNREAD)}, [])


def test_without_git_or_before_the_first_look_we_do_not_know() -> None:
    without_git, unread = shown((GAME,), {"hafen": None}), shown((GAME,), {})
    assert handovers(without_git) == {"spiel": Handover(HandoverStand.NO_GIT)}
    assert handovers(unread) == {"spiel": Handover(HandoverStand.UNREAD)}
    assert (missing(without_git), missing(unread)) == ([], [])


@pytest.mark.parametrize("team", [None, Team()])
def test_an_office_without_roles_has_no_handovers(team: Team | None) -> None:
    guest = replace(GAME, role=None)
    assert handovers(shown((guest,), on_git(), team)) == {"spiel": None}


def test_when_two_roles_fit_the_one_that_owes_counts() -> None:
    both = person("beide", name="Grafik", role="Spiel", condition=FREE)
    state = with_commits(
        commit(2, "grafik/TURM.md"),
        people=(both,),
        board=at_board((Actor("frueher", "Vorher", "Spiel"), 1)),
    )
    assert missing(state) == ["beide"]
    assert handovers(state) == {"beide": Handover(NONE_YET, commits_since=1)}


FILES = ["spiel/UEBERGABE.md", "spiel/KRAN.md", "grafik/UEBERGABE.md", "grafik/TURM.md", "X.md"]
TOWN = [
    person(name, name=name, role=role, condition=FREE)
    for name, role in {
        "a": "Spiel",
        "b": "Spiel",
        "Grafik": "Spiel",
        "d": "Grafik",
        "e": None,
        "f": "Koch",  # Die drei stehen nicht im Team.
        "g": "koch",
        "Koch": "Ton",
    }.items()
]


@settings(max_examples=1000)  # Mit 100 bliebe ein Fehler bei seltenen Rollen oft unentdeckt.
@given(
    st.lists(
        st.tuples(
            st.integers(0, 3),
            st.lists(st.sampled_from(FILES), max_size=2, unique=True),
            st.lists(st.sampled_from([each.id for each in TOWN]), max_size=2, unique=True),
        ),
        max_size=4,
    ),
    st.lists(st.sampled_from(TOWN), unique=True),
    st.none() | st.lists(st.tuples(st.sampled_from(TOWN), st.integers(0, 3)), max_size=3),
    st.sampled_from([TEAM, None]),
)
def test_the_card_and_the_light_never_contradict_each_other(
    history: list[tuple[int, list[str], list[str]]],
    people: list[Person],
    handed: list[tuple[Person, int]] | None,
    team: Team | None,
) -> None:
    commits = [replace(commit(at, *docs), id=str(n)) for n, (at, docs, _) in enumerate(history)]
    makers = {str(number): tuple(made) for number, (_, _, made) in enumerate(history)}
    board = None
    if handed is not None:
        board = at_board(*((Actor(who.id, who.name, who.role), at) for who, at in handed))
    state = shown(tuple(people), on_git(*commits, makers=makers), team, board)
    owing = {key for key, found in handovers(state).items() if found and found.commits_since}
    waits_for = missing(state)
    assert {key for key in waits_for if key} <= owing
    # Umgekehrt genauso: Sagt eine Karte, dass eine fehlt, ist die Ampel nicht grün.
    assert not owing or waits_for


def on_git(*commits: Commit, makers: Mapping[str, tuple[str, ...]] | None = None) -> Checkouts:
    return {"hafen": Checkout(Repository(NOON, commits=commits), makers or {})}


@pytest.mark.parametrize("who", [Actor("spiel", "Kräne"), Actor("früher", "Vorher", "spiel")])
def test_whoever_has_or_had_the_role_hands_over_for_it(who: Actor) -> None:
    git = on_git(commit(3, "spiel/TOR.md"), commit(9, "spiel/KRAN.md"))
    late = shown((GAME, ART), git, board=at_board((who, 5)))
    assert (handovers(late)["spiel"], missing(late)) == (written(5, 1), ["spiel"])
    done = shown((GAME, ART), git, board=at_board((who, 1)))
    assert (handovers(done)["spiel"], missing(done)) == (written(1), [])


def test_a_commit_in_the_very_second_of_the_handover_is_in_it() -> None:
    state = shown(
        (GAME,), on_git(commit(5, "spiel/KRAN.md")), board=at_board((Actor("spiel", "Kräne"), 5))
    )
    assert handovers(state)["spiel"] == written(5)


def test_a_role_needs_no_folder_and_no_team() -> None:
    cook = person("koch", name="Suppe", role="Koch", condition=FREE)
    git = on_git(
        commit(2, "suppe.md"), commit(8, "salz.md"), makers={"2": ("koch",), "8": ("koch",)}
    )
    none = shown((cook,), git, None, at_board())
    assert handovers(none)["koch"] == Handover(NONE_YET, None, 2)
    assert missing(none) == ["koch"]
    done = shown((cook,), git, None, at_board((Actor("koch", "Suppe", "Koch"), 4)))
    assert handovers(done)["koch"] == written(4, 1)
    assert missing(done) == ["koch"]
    newer = shown((cook,), git, None, at_board((Actor("koch", "Suppe", "Koch"), 1)))
    assert (handovers(newer)["koch"], missing(newer)) == (written(1), [])
    # Ebenso eine, die nur im Büro dazukam und nicht in ABLAUF.md steht. Zwei teilen sie sich.
    second = replace(cook, id="koch2", name="Salat", role="koch")
    both = shown((GAME, cook, second), git, TEAM, at_board((Actor("koch2", "Salat"), 4)))
    assert [handovers(both)[key] for key in ("koch", "koch2")] == [written(4, 1)] * 2
    assert missing(both) == ["koch"]
    # Auch wo noch nie jemand etwas ans Board schrieb. Ohne Rolle fragt niemand danach.
    assert handovers(shown((cook,), git, None))["koch"] == Handover(NONE_YET, None, 2)
    guest = replace(cook, role=None)
    assert handovers(shown((guest,), git, None, at_board()))["koch"] is None
    assert handovers(shown((guest,), git, TEAM, at_board()))["koch"] == Handover(
        HandoverStand.NO_ROLE
    )


def test_the_light_waits_for_a_handover_on_every_card() -> None:
    held = (
        Held(12, Actor("spiel", "Kräne"), None),
        Held(13, Actor("grafik", "Bilder"), NOON),
        Held(14, Actor("fort", "Fort"), None),  # Kennt das Büro nicht mehr.
    )
    state = shown((GAME, ART), on_git(), board=at_board(held=held))
    assert [(row.person, german(row.reason)) for row in state.closing.obstacles] == [
        ("spiel", "Kräne hat an Karte 12 noch keine Übergabe geschrieben.")
    ]
    gone = replace(GAME, condition=Condition.AWAY)
    assert shown((gone, ART), on_git(), board=at_board(held=held)).closing.ready
