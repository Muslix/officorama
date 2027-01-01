"""Wem gehört ein Commit? Was nicht eindeutig ist, dem Team."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from officorama.buero.domain.commits import credited, inside, names_card, of_today
from officorama.buero.domain.readings import Checkout, Condition, Office, Person, Relief
from officorama.buero.domain.state import Readings, assemble
from officorama.git.domain.repository import Commit, Repository, Worktree
from officorama.team.domain.team import Role, Team
from tests.unit.offices import NOON, person

MAIN = Worktree("D:/Hafen", main=True)
CRANE = Worktree("D:/Hafen/.claude/worktrees/kran")
ROLES = (Role("Spiel", "spiel"), Role("Grafik", "grafik"), Role("Tester", "grafik/tests"))
GAME, ART = person("spiel", role="Spiel"), person("grafik", role="Grafik")
NEW = person("neu", name="Neue Karte")


def commit(*docs: str, identifier: str = "1", at: datetime = NOON) -> Commit:
    return Commit(identifier, at, f"Commit {identifier}", docs)


def owner(
    *docs: str,
    makers: tuple[str, ...] = (),
    people: tuple[Person, ...] = (GAME, ART, NEW),
    roles: tuple[Role, ...] = ROLES,
) -> tuple[str | None, str | None]:
    """Person und Rolle."""
    checkout = Checkout(Repository(NOON, commits=(commit(*docs),)), {"1": makers})
    [credit] = credited(checkout, people, roles)
    return credit.person and credit.person.id, credit.role and credit.role.name


def test_whoever_works_alone_in_a_worktree_made_it() -> None:
    assert owner(makers=("spiel",)) == ("spiel", "Spiel")
    assert owner("grafik/UEBERGABE.md", makers=("spiel",)) == ("spiel", "Spiel")
    assert owner(makers=("neu",)) == ("neu", None)


def test_in_the_main_folder_the_folder_of_the_role_decides() -> None:
    assert owner("spiel/KRAN.md") == ("spiel", "Spiel")
    assert owner("Spiel/KRAN.md", "AUFGABEN.md") == ("spiel", "Spiel")


@pytest.mark.parametrize(
    "docs",
    [
        (),
        ("AUFGABEN.md",),
        ("spielplatz/KRAN.md",),
        ("spiel/KRAN.md", "grafik/KRAN.md"),
    ],
)
def test_what_is_not_clear_belongs_to_the_team(docs: tuple[str, ...]) -> None:
    assert owner(*docs) == (None, None)


def test_two_with_the_same_role_and_nobody_with_it() -> None:
    second = person("spiel2", role="Spiel")
    assert owner("spiel/KRAN.md", people=(GAME, second)) == (None, "Spiel")
    assert owner("spiel/KRAN.md", people=(ART,)) == (None, "Spiel")


def test_after_a_relief_the_fresh_session_is_meant() -> None:
    """Die alte heißt noch wie die Rolle und sitzt noch im selben Worktree."""
    relief = Relief(NOON, "1", "Spiel", relieved=NOON)
    old = replace(GAME, name="Spiel", role=None, relief=relief, folder=CRANE.folder)
    fresh = person("frisch", name="Spiel (Hafen)", role="Spiel", folder=CRANE.folder)
    assert owner("spiel/KRAN.md", people=(old, fresh)) == ("frisch", "Spiel")
    assert inside(CRANE, (MAIN, CRANE), (old, fresh)) == [fresh]
    assert inside(CRANE, (MAIN, CRANE), (old,)) == [old]  # Noch arbeitet dort sonst niemand.


def test_two_in_one_worktree_are_told_apart_by_their_role() -> None:
    second = person("spiel2", role="Spiel")
    people = (GAME, second, ART)
    assert owner("spiel/KRAN.md", people=people, makers=("spiel", "grafik")) == ("spiel", "Spiel")
    assert owner(people=people, makers=("spiel", "grafik")) == (None, None)
    # Wer inzwischen keinen Platz mehr im Stand hat, zählt nicht mit.
    assert owner(people=(GAME,), makers=("spiel", "fort")) == ("spiel", "Spiel")


def test_somebody_is_in_the_worktree_nearest_to_their_folder() -> None:
    there = replace(GAME, folder="d:\\hafen\\.claude\\worktrees\\kran\\game")
    beside = replace(ART, folder="D:\\Hafen\\.claude\\worktrees\\kran-2")
    everywhere = (MAIN, CRANE)
    assert inside(CRANE, everywhere, (there, beside, NEW)) == [there]
    assert inside(MAIN, everywhere, (there, beside)) == []


def test_whoever_left_a_worktree_makes_room_for_the_next() -> None:
    gone = replace(GAME, folder=CRANE.folder, condition=Condition.AWAY)
    there = replace(ART, folder=CRANE.folder)
    assert inside(CRANE, (MAIN, CRANE), (gone, there)) == [there]
    assert inside(CRANE, (MAIN, CRANE), (gone,)) == [gone]


def test_today_begins_at_midnight_here_and_not_in_london() -> None:
    now = datetime(2026, 12, 28, 9, tzinfo=timezone(timedelta(hours=1)))
    midnight = now.replace(hour=0)
    commits = (
        commit(identifier="heute", at=midnight),
        commit(identifier="gestern", at=midnight - timedelta(seconds=1)),
    )
    found = credited(Checkout(Repository(now, commits=commits)), (), ())
    assert [credit.commit.id for credit in of_today(found, now)] == ["heute"]


def test_a_commit_taken_over_into_another_branch_counts_once() -> None:
    copy = replace(commit("spiel/KRAN.md"), id="kopie")
    original = replace(commit(), id="original")
    for commits in ((copy, original), (original, copy)):
        found = credited(Checkout(Repository(NOON, commits=commits)), (GAME,), ROLES)
        [credit] = of_today(found, NOON)
        assert (credit.commit.id, credit.person) == ("kopie", GAME)


def test_a_commit_taken_over_stays_with_whoever_made_it() -> None:
    copy, original = replace(commit(), id="kopie"), replace(commit(), id="original")
    checkout = Checkout(
        Repository(NOON, commits=(copy, original)),  # Git nennt die Kopie zuerst.
        {"kopie": ("grafik",), "original": ("spiel",)},
    )
    [credit] = of_today(credited(checkout, (GAME, ART), ROLES), NOON)
    assert (credit.commit.id, credit.person) == ("original", GAME)


def test_the_latest_work_comes_first_even_when_a_branch_moved_later() -> None:
    minutes = [3, 1, 2]
    commits = tuple(
        commit(identifier=str(minute), at=NOON - timedelta(minutes=minute)) for minute in minutes
    )
    found = of_today(credited(Checkout(Repository(NOON, commits=commits)), (), ()), NOON)
    assert [credit.commit.id for credit in found] == ["1", "2", "3"]


def test_every_office_shows_its_own_commits() -> None:
    offices = (
        Office("hafen", "Hafen", "D:\\Hafen"),
        Office("verein", "Verein", "D:\\Verein"),
        Office("neu", "Neu", "D:\\Neu"),
    )
    commits = (commit("spiel/KRAN.md", identifier="2"), commit(identifier="1"))
    state = assemble(
        NOON,
        Readings(
            offices=offices,
            people=(GAME, ART, person("verein", "verein", role="Spiel")),
            teams={"hafen": Team(roles=ROLES)},
            checkouts={"hafen": Checkout(Repository(NOON, commits=commits)), "verein": None},
        ),
        (),
    )
    harbour, club, unread = state.offices
    assert {member.person.id: member.commits for member in harbour.members} == {
        "spiel": commits[:1],
        "grafik": (),
    }
    assert harbour.team_commits == commits[1:]
    assert club.members[0].commits is club.team_commits is unread.team_commits is None


@pytest.mark.parametrize(
    ("title", "named"),
    [
        ("Karte 12: Greifer hält", True),
        ("fix: Greifer hält (Karte #12)", True),
        ("Greifer, card 12", True),
        ("Karte 123: Kai", False),
        ("Postkarte 12", False),
        ("Kai fertig (#12)", False),
    ],
)
def test_a_commit_belongs_to_the_card_it_names(title: str, named: bool) -> None:
    assert names_card(title, 12) is named
