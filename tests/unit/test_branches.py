"""Wem ein Branch gehört, ob er weg kann und was die Wand davon zählt."""

from dataclasses import replace
from datetime import timedelta

import pytest

from officorama.buero.domain.branches import Standing, in_brief, is_news, maker_of, viewed
from officorama.buero.domain.commits import card_in, card_of_branch
from officorama.buero.domain.readings import Checkout, Condition, Person, Relief
from officorama.git.domain.branches import BranchState, Logged, Overview
from officorama.git.domain.repository import Branch, Commit, Repository, Taken, Worktree
from officorama.team.domain.team import Role
from tests.unit.offices import NOON, person

HOME, CRANE, LIGHT = (
    "D:/Hafen",
    "D:/Hafen/.claude/worktrees/kran",
    "D:/Hafen/.claude/worktrees/licht",
)
ART, GAME = Role("Grafik", "grafik"), Role("Spiel", "spiel")
SPARE = Branch("kran", "k1", CRANE)
ROOT = Commit("m1", NOON, "Anfang", ("spiel/UEBERGABE.md",))


def checkout(*branches: Branch, changed: int = 0, main_changed: int = 0) -> Checkout:
    places = (
        Worktree(HOME, main=True, changed=main_changed),
        Worktree(CRANE, changed=changed),
        Worktree(LIGHT),
    )
    return Checkout(Repository(NOON, places, branches=branches, sign="1"))


def overview(*branches: Branch, titles: dict[str, str] | None = None) -> Overview:
    def last(branch: Branch) -> Commit:
        title = (titles or {}).get(branch.tip, "Stand")
        return ROOT if branch.tip == "m1" else Commit(branch.tip, NOON, title, ("grafik/A.md",))

    states = tuple(BranchState(branch, last(branch)) for branch in branches)
    log = tuple(Logged(state.last, ("m1",)) for state in states)
    main = BranchState(Branch("main", "m1", HOME), ROOT)
    return Overview(main, states, (*log, Logged(ROOT)), more=True)


def standing(branch: Branch, *people: Person, changed: int = 0) -> Standing:
    [row] = viewed(overview(branch), checkout(branch, changed=changed), people, ()).rows
    counted = in_brief(checkout(branch, changed=changed), people).open
    assert counted == (row.standing is not Standing.DONE), "Wand und Ansicht zählen gleich"
    return row.standing


def test_three_kinds_of_branches() -> None:
    there = person("spiel", folder=f"{CRANE}/game")
    gone = replace(there, condition=Condition.AWAY)
    relieved = replace(there, relief=Relief(NOON, "1", "Spiel", relieved=NOON))
    merged = replace(SPARE, taken=Taken.MERGED)
    assert standing(SPARE, there) is Standing.WORKING
    assert standing(SPARE, gone) is Standing.WAITING
    assert standing(SPARE, relieved) is Standing.WAITING
    assert standing(SPARE, changed=1) is Standing.WORKING
    # Was jemand noch braucht, kann nie weg, auch wenn schon alles im Hauptbranch ist.
    assert standing(merged, there) is Standing.WORKING
    assert standing(merged, changed=1) is Standing.WORKING
    assert standing(merged, gone) is Standing.DONE
    assert standing(replace(merged, taken=Taken.BY_CONTENT)) is Standing.DONE
    assert standing(replace(merged, worktree=None), there) is Standing.DONE
    assert standing(replace(SPARE, worktree="D:/weg", lost=True)) is Standing.WAITING
    assert standing(replace(SPARE, worktree=HOME), person("p", folder=HOME)) is Standing.WORKING


def test_the_main_folder_is_always_needed() -> None:
    """Auch ohne Branch und mit allem in `main`: Aufräumen lässt sich dort nichts."""
    loose = Branch(None, "m1", HOME, taken=Taken.MERGED)
    assert standing(loose) is Standing.WORKING
    assert standing(replace(loose, taken=None)) is Standing.WAITING
    assert standing(replace(loose, worktree=CRANE)) is Standing.DONE
    # Ein Branch, der dort nur ausgecheckt ist, kann nach einem Wechsel weg.
    assert standing(replace(loose, name="kran")) is Standing.DONE


def test_a_branch_belongs_to_whoever_sits_there_or_wrote_last() -> None:
    game = person("spiel", name="Kräne", role="Spiel", folder=CRANE)
    art = person("grafik", name="Pinsel", role="Grafik", folder=HOME)
    loose = Branch("nebel", "n1")
    fresh = Branch("neu", "m1")

    def names(*people: Person) -> list[str | None]:
        found = viewed(overview(SPARE, loose, fresh), checkout(SPARE), people, (ART, GAME))
        return [row.maker.name for row in found.rows]

    # `neu` endet noch am Hauptbranch: Wer dort zuletzt committet hat, hat damit nichts zu tun.
    assert names(game, art) == ["Kräne", "Pinsel", None]
    assert names(art) == ["Pinsel", "Pinsel", None]
    assert names() == ["Grafik", "Grafik", None]
    two = replace(game, id="zwei", name="Zwei")
    assert names(game, two) == ["Grafik", "Grafik", None], "zwei im selben Worktree"


def test_commits_know_their_maker_card_and_branches() -> None:
    game = person("spiel", name="Kräne", role="Spiel", folder=CRANE)
    known = replace(checkout(SPARE), makers={"k1": ("spiel",)})
    titles = {"k1": "Karte 12: Greifer", "n1": "Nebel"}
    twin = Branch("kopie", "k1")
    loose = Branch(None, "n1", LIGHT)
    view = viewed(overview(SPARE, twin, loose, titles=titles), known, (game,), (ART,))
    crane, _, fog, root = view.commits
    assert (crane.maker.name, crane.card, crane.tips) == ("Kräne", 12, ("kran", "kopie"))
    assert (fog.maker.name, fog.card, fog.tips) == ("Grafik", None, ())
    assert (root.maker.name, root.tips) == (None, ("main",))
    assert [row.card for row in view.rows] == [12, 12, None]
    assert view.more
    assert view.main_folder
    assert view.main_folder.folder == HOME
    assert maker_of(Commit("k1", NOON, "Kran"), known, (game,), ()).person == game


def test_without_a_main_branch_and_before_the_first_round() -> None:
    nothing = Checkout(Repository(NOON))
    view = viewed(replace(overview(SPARE), main=None), nothing, (), ())
    assert (view.main, view.main_folder) == (None, None)
    assert [row.standing for row in view.rows] == [Standing.WAITING]


def test_the_sign_changes_with_everything_the_view_shows() -> None:
    there = person("spiel", folder=CRANE)
    before = in_brief(checkout(SPARE), (there,)).sign
    assert in_brief(checkout(SPARE), (there,)).sign == before
    # Dass die Zeit vergeht oder jemand etwas anderes tut, ist nichts Neues.
    assert in_brief(checkout(SPARE), (replace(there, sentence="Tippt"),)).sign == before
    moved = checkout(SPARE)
    moved = replace(moved, repository=replace(moved.repository, sign="2"))
    others = {
        in_brief(checkout(SPARE, changed=1), (there,)).sign,
        in_brief(checkout(SPARE, main_changed=1), (there,)).sign,
        in_brief(checkout(SPARE), ()).sign,
        in_brief(checkout(SPARE), (replace(there, condition=Condition.AWAY),)).sign,
        in_brief(checkout(replace(SPARE, taken=Taken.BY_CONTENT)), (there,)).sign,
        in_brief(moved, (there,)).sign,
    }
    assert len(others | {before}) == 7


def test_the_wall_hears_of_it_only_if_the_view_knows_more() -> None:
    assert not is_news(overview(SPARE), checkout(SPARE))
    assert is_news(overview(replace(SPARE, taken=Taken.BY_CONTENT)), checkout(SPARE))


@pytest.mark.parametrize(
    ("title", "number"),
    [("Karte 12: Kran", 12), ("Fertig (card #7)", 7), ("Kran (#12)", None), ("Landkarte 3", None)],
)
def test_a_commit_names_a_card(title: str, number: int | None) -> None:
    assert card_in(title) == number


@pytest.mark.parametrize(
    ("name", "number"),
    [
        ("karte-12-kran", 12),
        ("agent/Karte_7", 7),
        ("card/3", 3),
        ("spiel-karte12", 12),
        ("landkarte-3", None),
        ("kran-12", None),
    ],
)
def test_a_branch_names_a_card(name: str, number: int | None) -> None:
    assert card_of_branch(name) == number


def test_a_commit_later_than_the_round_is_still_shown() -> None:
    late = Commit("n9", NOON + timedelta(hours=1), "Neu")
    assert maker_of(late, checkout(), (), ()).name is None
