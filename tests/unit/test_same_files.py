"""Karten an denselben Dateien gehen nacheinander hinaus (docs/adr/0091-dieselben-dateien.md)."""

import threading
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.application.board import Arrangement
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import THE_OFFICE, USER, Actor, Meant
from officorama.board.domain.card import Column, Priority, Texts
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.history import What
from officorama.board.domain.rules import Draft
from officorama.board.domain.same_files import InTheWay
from officorama.buero.domain.readings import Checkout, Condition
from officorama.buero.domain.state import Readings
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.git.domain.repository import Repository, Strand, Touched, Worktree
from tests.unit.test_dispatching import LONG_AGO, World

CRANE, QUAY, LAMP = "game/hafen/kran.gd", "game/hafen/kai.gd", "game/licht/lampe.gd"
LEAD = Actor("l", "Leitung", "Leitung")


def place(name: str) -> str:
    return f"D:\\Hafen\\.claude\\worktrees\\{name}"


class Files(World):
    """Dazu Git: wer in welchem Worktree welche Dateien geändert hat. Industrie ist `b`."""

    def __init__(self, folder: Path) -> None:
        self.touched: list[Touched] = []
        super().__init__(folder)
        self.comes("b", "Industrie")

    def readings(self) -> Readings:
        trees = {each.strand.worktree for each in self.touched if each.strand.worktree}
        trees |= {each.folder for each in self.staff.values()}
        worktrees = tuple(
            Worktree(folder, main=folder == "D:\\Hafen") for folder in sorted({"D:\\Hafen", *trees})
        )
        git = Checkout(Repository(self.now, worktrees, (), touched=tuple(self.touched)))
        return replace(super().readings(), checkouts={"hafen": git})

    def card(self, *files: str, role: str = "Spiel", **values: Any) -> int:
        """Eine Karte, an der diese Dateien stehen."""
        texts = Texts(f"An {files}", files=files)
        draft = Draft(texts, Column.NEXT, meant_for=Meant(role))
        return self.board.create("hafen", replace(draft, **values), USER)

    def running(self, *files: str, who: str = "a") -> int:
        """Daran arbeitet gerade jemand."""
        number = self.card(*files, role=self.staff[who].role or "")
        self.board.take("hafen", number, self.actor(who))
        self.works(who)
        return number

    def on_branch(self, branch: str | None, *files: str, who: str | None = None) -> None:
        folder = place(branch or "lose") if who else None
        self.touched.append(Touched(Strand(branch, folder), frozenset(files)))
        if who and folder:
            self.set(who, folder=folder)

    def hand_in(self, number: int, branch: str, who: str = "a") -> None:
        handed = HandedIn(Tip("c0ffee", branch), Whereabouts(Reach.WAITING))
        self.board.submit("hafen", number, self.actor(who), handed_in=handed)
        self.is_free(who)

    def does(self, who: str, number: int) -> None:
        """Liest, was ihm zugestellt wurde, und macht es fertig."""
        self.reads(who)
        self.later(1)
        self.works(who)
        self.board.take("hafen", number, self.actor(who))
        self.board.submit("hafen", number, self.actor(who))
        self.is_free(who)

    def out(self) -> dict[int, str]:
        """Was zugestellt ist, und an wen."""
        found = Counting(self.store).tallies()["hafen"].dispatch.out
        return {each.number: each.to.id for each in found}

    def waits(self) -> dict[int, tuple[InTheWay, ...]]:
        return {each.number: each.obstacles for each in self.shown().file_waits}


@pytest.fixture
def world(tmp_path: Path) -> Files:
    return Files(tmp_path)


# Zwei Karten an derselben Datei


def test_the_second_waits_for_the_first_and_the_third_goes_before(world: Files) -> None:
    first = world.running(CRANE)
    second, third = world.card(CRANE, role="Industrie"), world.card(LAMP, role="Industrie")
    world.tend(times=3)
    assert world.out() == {third: "b"}
    assert world.waits() == {second: (InTheWay((CRANE,), card=first),)}
    assert world.history(second)[-1] is What.HELD_BACK
    # Die dritte ist vorbei, die erste noch nicht.
    world.does("b", third)
    world.board.submit("hafen", first, world.actor("a"))
    world.board.approve("hafen", third, USER)
    world.later(60)
    world.tend(times=2)
    assert second not in world.out()
    world.board.approve("hafen", first, USER)
    world.later(60)
    world.tend(times=2)
    assert (world.out(), world.waits()) == ({second: "b"}, {})
    assert world.history(second)[-3:] == [What.HELD_BACK, What.LET_GO, What.DELIVERED]


@pytest.mark.parametrize(
    ("running", "waiting", "named"),
    [
        ("game/hafen", CRANE, CRANE),
        ("game/hafen/", CRANE, CRANE),
        (CRANE, "game/hafen/*.gd", CRANE),
        ("*.gd", CRANE, CRANE),
        ("Game\\Hafen\\kran.gd", CRANE, CRANE),
    ],
)
def test_folders_and_patterns_count(world: Files, running: str, waiting: str, named: str) -> None:
    first = world.running(running)
    second = world.card(waiting, role="Industrie")
    world.tend()
    assert world.out() == {}
    [[found]] = world.waits().values()
    assert (found.card, found.files[0].replace("\\", "/").casefold()) == (first, named)
    assert world.history(second)[-1] is What.HELD_BACK


def test_what_everybody_changes_does_not_count(world: Files) -> None:
    world.running("docs/STATUS.md", "game/texte.csv")
    status = world.card("docs/STATUS.md", "game/texte.csv", role="Industrie")
    world.tend()
    assert world.out() == {}
    world.office = replace(world.office, shared_files=("docs/STATUS.md", "game/*.csv"))
    world.on_branch("alt", "game/texte.csv")
    world.tend()
    assert world.out() == {status: "b"}


def test_a_card_without_files_goes_out_and_is_named_by_nobody(world: Files) -> None:
    world.running()
    world.on_branch("licht", CRANE)
    unknown = world.card(role="Industrie")
    world.tend()
    assert (world.out(), world.waits()) == ({unknown: "b"}, {})


def test_two_go_out_in_the_same_round_only_if_they_do_not_meet(world: Files) -> None:
    first, second = world.card(CRANE), world.card(CRANE, role="Industrie")
    world.tend()
    assert world.out() == {first: "a"}
    assert world.waits() == {second: (InTheWay((CRANE,), card=first),)}


def test_her_own_card_does_not_stop_her(world: Files) -> None:
    """Auch nicht ihr Branch: Darauf baut sie weiter."""
    first = world.running(CRANE)
    world.on_branch("kran", CRANE, who="a")
    world.hand_in(first, "kran")
    second = world.card(CRANE)
    world.later(60)
    world.tend()
    assert world.out() == {first: "b", second: "a"}


def test_whoever_checks_changes_nothing(world: Files) -> None:
    first = world.running(CRANE)
    world.on_branch("kran", CRANE, who="a")
    world.hand_in(first, "kran")
    world.running(CRANE, who="b")
    world.comes("t", "Tester")
    world.tend()
    assert world.out() == {first: "t"}


# Was Git sieht


def test_a_branch_without_a_card_is_in_the_way(world: Files) -> None:
    world.on_branch("prototyp", CRANE, QUAY)
    number = world.card("game/hafen", role="Industrie")
    world.tend()
    assert world.out() == {}
    assert world.waits() == {number: (InTheWay((QUAY, CRANE), branch="prototyp"),)}
    world.touched.clear()
    world.tend()
    assert world.out() == {number: "b"}


def test_a_renamed_file_counts_with_both_names(world: Files) -> None:
    """Git nennt den alten und den neuen."""
    world.on_branch("umzug", "game/alt/kran.gd", CRANE)
    old, new = world.card("game/alt/kran.gd"), world.card(CRANE, role="Industrie")
    world.tend()
    assert world.out() == {}
    assert [each.files for (each,) in world.waits().values()] == [("game/alt/kran.gd",), (CRANE,)]
    assert {*world.waits()} == {old, new}


def test_the_branch_of_a_running_card_counts_as_the_card(world: Files) -> None:
    """Was an ihr fehlt, sieht Git."""
    first = world.running()
    world.on_branch("kran", CRANE, who="a")
    world.card(CRANE, role="Industrie")
    world.tend()
    assert [*world.waits().values()] == [(InTheWay((CRANE,), card=first),)]


def test_handed_in_but_not_merged_is_still_in_the_way(world: Files) -> None:
    first = world.running()
    world.on_branch("kran", CRANE)
    world.hand_in(first, "kran")
    world.board.approve("hafen", first, USER)
    world.works("a")
    second = world.card(CRANE, role="Industrie")
    world.tend()
    assert world.waits() == {second: (InTheWay((CRANE,), card=first),)}


@pytest.mark.parametrize("present", [True, False])
def test_uncommitted_counts_only_while_somebody_is_there(world: Files, present: bool) -> None:
    world.touched.append(Touched(Strand(None, "D:\\Hafen"), uncommitted=frozenset({CRANE})))
    condition = Condition.WORKING if present else Condition.AWAY
    world.set("a", folder="D:\\Hafen", condition=condition)
    world.set("b", folder=place("band"))
    number = world.card(CRANE, role="Industrie")
    world.tend()
    assert world.waits() == ({number: (InTheWay((CRANE,)),)} if present else {})
    assert world.out() == ({} if present else {number: "b"})


def in_the_main_folder(world: Files, *files: str, who: str = "ab") -> None:
    world.touched.append(Touched(Strand(None, "D:\\Hafen"), uncommitted=frozenset(files)))
    for each in who:
        world.set(each, folder="D:\\Hafen")


def test_what_a_colleague_leaves_open_in_the_same_folder_counts(world: Files) -> None:
    """Beide sitzen im Hauptordner, und an der laufenden Karte steht keine Datei."""
    world.comes("t", "Tester")
    first = world.running()
    in_the_main_folder(world, CRANE)
    second = world.card(CRANE, role="Industrie")
    world.tend()
    assert (world.out(), world.waits()) == ({}, {second: (InTheWay((CRANE,)),)})
    # Auch zwischen zwei Zügen und beim Prüfen liegt es noch offen da.
    world.is_free("a")
    world.board.submit("hafen", first, world.actor("a"))
    world.later(60)
    world.tend()
    assert second not in world.out()
    world.board.approve("hafen", first, USER)
    world.tend()
    assert world.out() == {second: "b"}


def test_what_lies_open_in_her_folder_is_hers_if_nobody_else_has_a_card(world: Files) -> None:
    in_the_main_folder(world, CRANE)
    world.works("a")
    number = world.card(CRANE, role="Industrie")
    world.tend()
    assert (world.out(), world.waits()) == ({number: "b"}, {})


def test_a_colleague_who_left_does_not_count_in_the_same_folder(world: Files) -> None:
    world.running()
    in_the_main_folder(world, CRANE)
    world.set("a", condition=Condition.AWAY)
    number = world.card(CRANE, role="Industrie")
    world.tend()
    assert world.out() == {number: "b"}


def test_on_her_own_branch_only_what_others_leave_open_counts(world: Files) -> None:
    """`a` baut in dem Ordner weiter, in dem `b` ihren Branch abgegeben hat."""
    first = world.running(who="b")
    strand = Strand("band", place("band"))
    world.touched.append(Touched(strand, frozenset({CRANE}), uncommitted=frozenset({QUAY})))
    world.set("b", folder=place("band"))
    world.hand_in(first, "band", "b")
    world.board.approve("hafen", first, USER)
    world.running(LAMP)
    world.set("a", folder=place("band"))
    quay, crane = world.card(QUAY, role="Industrie"), world.card(CRANE, role="Industrie")
    world.later(60)
    world.tend()
    assert world.out() == {crane: "b"}
    assert world.waits() == {quay: (InTheWay((QUAY,), branch="band"),)}


def test_a_worktree_without_a_branch_is_not_the_main_folder(world: Files) -> None:
    world.on_branch(None, CRANE, who="a")
    world.works("a")
    number = world.card(CRANE, role="Industrie")
    assert world.waits() == {number: (InTheWay((CRANE,), worktree="lose"),)}
    world.dispatching.give("b")
    assert f"im Worktree lose ändert jemand {CRANE}" in world.letters("b")[0].text


def test_a_folder_without_git_knows_only_the_cards(world: Files) -> None:
    first = world.running(CRANE)
    world.readings = lambda: replace(super(Files, world).readings(), checkouts={"hafen": None})
    second = world.card(CRANE, role="Industrie")
    assert world.waits() == {second: (InTheWay((CRANE,), card=first),)}


# Im Kreis


def both_returned(world: Files) -> tuple[int, int]:
    """Zwei Karten mit eigenem Branch an derselben Datei liegen wieder unter „Als Nächstes“."""
    numbers: list[int] = []
    for who, branch in (("a", "kran"), ("b", "band")):
        number = world.running(CRANE, who=who)
        world.touched.append(Touched(Strand(branch), frozenset({CRANE})))
        world.hand_in(number, branch, who)
        numbers.append(number)
    # Andere sollen sie bekommen: Den eigenen Branch baut jeder einfach weiter.
    for who, number in zip(("c", "d"), numbers, strict=True):
        world.comes(who, f"Rolle {who}")
        again = Arrangement(column=Column.NEXT, role=f"Rolle {who}", reason="Noch einmal.")
        world.board.arrange("hafen", number, again, USER)
        world.is_free("a")
    world.later(60)
    first, second = numbers
    return first, second


def test_two_that_wait_for_each_other_go_one_after_the_other(world: Files) -> None:
    first, second = both_returned(world)
    assert world.waits() == {second: (InTheWay((CRANE,), card=first),)}
    world.tend(times=3)
    assert world.out() == {first: "c"}


def test_a_returned_branch_still_stops_a_card_that_has_none(world: Files) -> None:
    """Ohne eigenen Branch ist es kein Kreis, auch wenn die zurückgegebene jetzt dahinter liegt."""
    first = world.running(CRANE)
    world.on_branch("kran", CRANE, who="a")
    world.hand_in(first, "kran")
    second = world.card(CRANE, role="Industrie")
    world.comes("t", "Tester")
    world.board.reopen("hafen", first, world.actor("t"), "Kiste fällt.")
    assert [each.number for each in world.delivering.look("hafen").ready] == [second, first]
    world.works("a")
    world.tend(times=2)
    assert world.out() == {}
    assert world.waits() == {second: (InTheWay((CRANE,), card=first),)}
    world.is_free("a")
    world.later(60)
    world.tend(times=2)
    assert world.out() == {first: "a"}


def test_whoever_waits_for_this_card_never_stops_it(world: Files) -> None:
    """Sonst wartete sie auf eine, die auf sie wartet."""
    first, second = both_returned(world)
    between = world.card()
    world.board.arrange("hafen", between, Arrangement(needs=(second,)), USER)
    world.board.arrange("hafen", first, Arrangement(needs=(between, second)), USER)
    world.tend(times=3)
    assert world.out()[second] == "d"
    assert first not in world.out()


def returned(world: Files, named: str, changed: str, role: str) -> int:
    """Eine Karte mit eigenem Branch, die wieder unter „Als Nächstes“ liegt, für jemand anderes."""
    number = world.running(named)
    branch = f"ast-{number}"
    world.touched.append(Touched(Strand(branch), frozenset({changed})))
    world.hand_in(number, branch)
    again = Arrangement(column=Column.NEXT, role=role, reason="Noch einmal.")
    world.board.arrange("hafen", number, again, USER)
    world.comes(role, role)
    return number


def test_a_returned_branch_stops_who_has_one_too_unless_they_wait_for_each_other(
    world: Files,
) -> None:
    """Die erste nennt den Kran, ihr Branch ändert bisher nur den Kai. Auf den wartet niemand."""
    first, second = returned(world, CRANE, QUAY, "Ton"), returned(world, CRANE, CRANE, "Grafik")
    assert [each.number for each in world.delivering.look("hafen").ready] == [first, second]
    assert world.waits() == {first: (InTheWay((CRANE,), card=second),)}
    world.later(60)
    world.tend(times=3)
    assert world.out() == {second: "Grafik"}


def test_three_that_wait_in_a_circle_go_one_after_the_other(world: Files) -> None:
    first = returned(world, CRANE, QUAY, "Ton")
    returned(world, LAMP, CRANE, "Grafik")
    third = returned(world, QUAY, LAMP, "Musik")
    assert world.waits() == {third: (InTheWay((QUAY,), card=first),)}
    world.later(60)
    world.tend()
    assert world.out() == {first: "Ton"}


def test_what_still_waits_for_something_else_stops_nobody_by_its_name(world: Files) -> None:
    """Nur ihr Branch zählt: An ihren Dateien ist noch nichts geschehen."""
    later = world.card(QUAY)
    world.board.arrange("hafen", later, Arrangement(priority=Priority.LOW), USER)
    world.works("a")
    number = world.card(QUAY, role="Industrie")
    world.tend()
    assert world.out() == {number: "b"}


def test_a_returned_branch_that_still_waits_for_something_is_in_the_way(world: Files) -> None:
    first, second = both_returned(world)
    world.board.arrange("hafen", first, Arrangement(needs=(world.card(role="Ton"),)), USER)
    world.tend()
    assert world.waits() == {second: (InTheWay((CRANE,), card=first),)}


# Wie lange


def waiting(world: Files) -> tuple[int, int]:
    first, second = world.running(CRANE), world.card(CRANE, role="Industrie")
    world.comes("l", "Leitung", condition=Condition.WORKING)
    world.tend()
    return first, second


def test_after_four_hours_the_lead_has_it(world: Files) -> None:
    _, second = waiting(world)
    world.later(timedelta(hours=4, seconds=-1).total_seconds())
    world.tend()
    assert world.history(second)[-1] is What.HELD_BACK
    world.later(1)
    world.tend(times=3)
    [*_, entry] = world.board.card("hafen", second).entries
    assert (entry.what, entry.who, entry.text) == (What.TO_LEAD, THE_OFFICE, CRANE)
    assert world.waits() == {}
    world.is_free("l")
    world.later(60)
    world.tend()
    [letter] = world.letters("l")
    assert CRANE in letter.text
    assert world.out() == {second: "l"}


def test_what_the_lead_decides_then_holds(world: Files) -> None:
    first, second = waiting(world)
    world.later(4 * 3600)
    world.tend()
    world.board.assign("hafen", second, Meant("Industrie"), LEAD)
    world.tend()
    assert world.out() == {second: "b"}
    [letter] = world.letters("b")
    assert f"Karte {first} ändert {CRANE}" in letter.text


def test_after_that_it_waits_again_like_any_other(world: Files) -> None:
    """Nahm sie jemand und gab sie zurück, fängt das Zählen von vorn an."""
    _, second = waiting(world)
    world.later(4 * 3600)
    world.tend()
    world.board.assign("hafen", second, Meant("Industrie"), LEAD)
    world.board.take("hafen", second, world.actor("b"))
    world.board.give_back("hafen", second, world.actor("b"))
    world.tend()
    assert world.history(second)[-1] is What.HELD_BACK


def test_a_restart_does_not_begin_the_count_anew(world: Files) -> None:
    _, second = waiting(world)
    world.later(2 * 3600)
    world.restart()
    world.tend()
    assert world.history(second) == [What.HELD_BACK]
    world.later(2 * 3600)
    world.restart()
    world.tend()
    assert world.history(second)[-1] is What.TO_LEAD


def test_what_rests_anyway_is_not_counted(world: Files) -> None:
    """Über Nacht wartet sie auf den Morgen, nicht auf die Dateien."""
    _, second = waiting(world)
    world.set_dispatch(on=False)
    world.later(3600)
    world.tend(times=2)
    assert world.history(second)[-1] is What.LET_GO
    world.later(8 * 3600)
    world.set_dispatch(on=True)
    world.tend()
    assert world.history(second)[-1] is What.HELD_BACK


def test_enough_people_working_counts_on(world: Files) -> None:
    _, second = waiting(world)
    world.set_dispatch(at_once=1)
    world.later(4 * 3600)
    world.tend(times=2)
    assert world.history(second)[-1] is What.TO_LEAD


def test_it_waits_only_for_files_if_somebody_could_take_it(world: Files) -> None:
    """Ist schon die Rolle selbst beschäftigt, zählt es noch nicht."""
    world.running(CRANE)
    second = world.card(CRANE, role="Industrie")
    world.works("b")
    world.tend()
    assert world.history(second) == []
    assert {*world.waits()} == {second}


def test_one_who_could_take_it_is_enough(world: Files) -> None:
    """Die erste hat `a` gebaut: Nur er käme niemandem in die Quere."""
    first = world.running(CRANE)
    world.on_branch("kran", CRANE)
    world.hand_in(first, "kran")
    world.board.approve("hafen", first, USER)
    world.comes("c", "Spiel", since=LONG_AGO - timedelta(hours=1))
    world.works("a")
    second = world.card(CRANE)
    world.tend()
    assert (world.out(), world.waits()) == ({}, {})
    world.is_free("a")
    world.later(60)
    world.tend()
    assert world.out() == {second: "a"}


# Zugleich und von Hand


def test_taken_by_hand_meanwhile_it_does_not_go_out(world: Files) -> None:
    """Zwischen dem Lesen und dem Zustellen nimmt jemand die andere Karte."""
    first, second = world.card(CRANE), world.card(CRANE, role="Industrie", priority=Priority.URGENT)
    once = [True]

    def takes() -> None:
        if once and once.pop():
            world.board.take("hafen", first, world.actor("a"))

    world.while_reading = takes
    world.tend()
    world.while_reading = lambda: None
    assert second not in world.out()
    assert world.letters("b") == ()


def test_both_buttons_at_once_give_both_cards_with_a_word_of_warning(world: Files) -> None:
    first, second = world.card(CRANE), world.card(CRANE, role="Industrie")
    together = threading.Barrier(2)

    def press(who: str) -> None:
        together.wait()
        world.dispatching.give(who)

    threads = [threading.Thread(target=press, args=(who,)) for who in "ab"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert world.out() == {first: "a", second: "b"}
    warned = [who for who in "ab" if "Achtung" in world.letters(who)[0].text]
    assert len(warned) == 1


def test_the_button_prefers_what_is_free_and_says_what_is_not(world: Files) -> None:
    first = world.running(CRANE)
    second = world.card(CRANE, role="Industrie", priority=Priority.URGENT)
    third = world.card(LAMP, role="Industrie")
    world.set_dispatch(on=False)
    member = world.member("b")
    assert member.next_card
    assert (member.next_card.number, member.next_collides) == (third, ())
    assert world.dispatching.give("b") == third
    world.does("b", third)
    world.later(60)
    member = world.member("b")
    assert member.next_card
    assert member.next_card.number == second
    assert member.next_collides == (InTheWay((CRANE,), card=first),)
    assert not member.comes_alone
    assert world.dispatching.give("b") == second
    assert f"Karte {first} ändert {CRANE}" in world.letters("b")[-1].text


def test_several_in_the_way_are_all_named(world: Files) -> None:
    first = world.running(CRANE)
    world.on_branch("prototyp", QUAY)
    world.touched.append(Touched(Strand(None, "D:\\Hafen"), uncommitted=frozenset({LAMP})))
    world.comes("c", "Ton", folder="D:\\Hafen", condition=Condition.WORKING)
    world.set("b", folder=place("band"))
    world.card(CRANE, QUAY, LAMP, role="Industrie")
    world.dispatching.give("b")
    text = world.letters("b")[0].text
    assert f"Karte {first} ändert {CRANE}" in text
    assert f"Branch prototyp ändert {QUAY}" in text
    assert LAMP in text


def test_held_back_and_let_go_are_written_once(world: Files) -> None:
    _, second = waiting(world)
    delivering = world.delivering
    assert not delivering.held_back("hafen", second, CRANE)
    assert delivering.let_go("hafen", second)
    assert not delivering.let_go("hafen", second)
    assert not delivering.waited("hafen", second, CRANE)
    assert not delivering.held_back("hafen", 999, CRANE)
    assert not delivering.waited("hafen", 999, CRANE)
