"""Alte Branches aufholen lassen, einen nach dem anderen (docs/spec.md, 3.4, und ADR 0066)."""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, Texts
from officorama.buero.application.catching_up import NothingBehindError
from officorama.buero.domain.catching_up import cards_waiting
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Condition, Pause
from officorama.git.domain.branches import RepositoryError
from officorama.steuerung.domain.background import Terminal
from tests.unit.main_branch import Quay
from tests.unit.offices import NOON

ASKED, WAITING, LEFT = "gebeten", "wartet", "liegen_geblieben"


@pytest.fixture
def quay(tmp_path: Path) -> Quay:
    """Niemand sitzt in einem Worktree, der Hauptbranch hat 41 Commits."""
    quay = Quay(tmp_path)
    for number in range(40):
        quay.git.lands(f"Nr. {number}", "a")
    return quay


def ask(quay: Quay, *branches: str) -> None:
    asyncio.run(quay.catching.ask("hafen", branches))


def step(quay: Quay, seconds: float = 5) -> None:
    quay.later(seconds)
    quay.catching.tend()


def test_the_one_most_cards_wait_for_comes_first_and_then_the_next(quay: Quay) -> None:
    far = quay.old("fern")
    few = quay.old("wenig", waiting=1, behind=35)
    many = quay.old("viel", waiting=2, behind=31)
    ask(quay)
    assert [(turn.branch, turn.waiting) for turn in quay.turns()] == [(many, 2), (few, 1), (far, 0)]
    assert quay.letters() == ()  # Erst die nächste Runde bittet jemanden.
    step(quay)
    [letter] = quay.letters()
    assert letter.text.startswith(
        f"Aufholen, vom Büro im Auftrag des Nutzers: Der Branch `{many}` liegt 31 Commits hinter "
        f"`main`. Hol `main` in `{many}`"
    )
    assert not letter.quiet
    assert quay.queue() == [(many, ASKED, None), (few, WAITING, None), (far, WAITING, None)]
    step(quay)
    quay.reads()
    quay.works()
    step(quay)
    assert len(quay.letters()) == 1
    quay.git.catches_up(many)
    quay.git.lands("Noch einer", "a")  # Dafür muss er nicht noch einmal ran.
    quay.is_free()
    step(quay)
    assert [turn[:2] for turn in quay.queue()] == [(few, ASKED), (far, WAITING)]
    assert f"`{few}`" in quay.letters()[-1].text


def test_all_means_only_who_needs_it_and_one_may_be_chosen(quay: Quay) -> None:
    near, clash = quay.old("nah", behind=3), quay.old("quer", behind=3, conflicts=("a.gd",))
    quay.old("fremd", unrelated=True)
    quay.old("neu", behind=0)
    ask(quay)
    assert [turn.branch for turn in quay.turns()] == [clash]
    ask(quay, near, clash, near)
    assert [turn.branch for turn in quay.turns()] == [clash, near]
    step(quay)
    assert "stößt mit ihm zusammen: a.gd" in quay.letters()[0].text
    ask(quay, clash)  # Zweimal gedrückt bittet niemanden zweimal.
    step(quay)
    assert len(quay.letters()) == 1


def test_there_must_be_something_to_catch_up(quay: Quay) -> None:
    fresh = quay.old("neu", behind=0)
    with pytest.raises(NothingBehindError):
        ask(quay)
    for branch in (fresh, "gibt-es-nicht"):
        with pytest.raises(NothingBehindError):
            ask(quay, branch)
    with pytest.raises(UnknownOfficeError):
        asyncio.run(quay.catching.ask("woanders"))
    with pytest.raises(UnknownOfficeError):
        quay.catching.stop("woanders")
    quay.git.broken = True
    with pytest.raises(RepositoryError):
        ask(quay)
    quay.catching.stop("hafen")
    assert quay.turns() == ()


def test_nobody_with_that_role_is_there(quay: Quay) -> None:
    lost, art = quay.old("wem", None, waiting=1), quay.old("bild", "Grafik")
    mine = quay.old("kran", behind=31)
    ask(quay)
    assert quay.queue()[0] == (lost, WAITING, "ohne_rolle")  # Das steht gleich da.
    step(quay)
    # Wer niemanden hat, hält die anderen nicht auf.
    assert quay.queue() == [
        (lost, WAITING, "ohne_rolle"),
        (art, WAITING, "nicht_da"),
        (mine, ASKED, None),
    ]
    assert [turn.who for turn in quay.turns()] == [None, "Grafik", "a"]
    quay.git.catches_up(mine)
    quay.comes("g", "Grafik")
    step(quay)
    assert quay.queue() == [(lost, WAITING, "ohne_rolle"), (art, ASKED, None)]


def test_who_made_it_is_asked_before_others_of_the_role(quay: Quay) -> None:
    quay.comes("b")
    branch = quay.old("kran", maker="b")
    ask(quay)
    step(quay)
    assert (quay.letters(), len(quay.letters("b"))) == ((), 1)
    assert quay.queue() == [(branch, ASKED, None)]


def test_who_built_the_card_counts_more_than_for_whom_it_was(quay: Quay) -> None:
    quay.comes("g", "Grafik")
    number = quay.add("Bild", "Grafik")
    quay.board.take("hafen", number, quay.actor("g"))
    quay.board.submit("hafen", number, quay.actor("g"))
    quay.git.branch(f"karte-{number}-bild", behind=40)
    quay.git.branch("ohne-karte", behind=40, maker="a")
    ask(quay)
    assert {turn.branch: turn.who for turn in quay.turns()} == {
        f"karte-{number}-bild": "Grafik",
        "ohne-karte": "Spiel",
    }


def test_who_is_busy_is_left_alone_even_with_a_card_of_her_own(quay: Quay) -> None:
    branch = quay.old("kran")
    quay.board.take("hafen", quay.add("Eigene"), quay.actor("a"))
    quay.works()
    ask(quay)
    step(quay)
    assert quay.queue() == [(branch, WAITING, "nicht_frei")]
    quay.is_free()
    quay.set("a", mute=True)
    step(quay, 30)
    assert quay.queue() == [(branch, WAITING, "nicht_frei")]
    quay.set("a", mute=False)
    step(quay)
    assert quay.queue() == [(branch, ASKED, None)]


def test_in_the_evening_nobody_begins(quay: Quay) -> None:
    branch, office = quay.old("kran"), quay.office
    ask(quay)
    quay.office = replace(office, evening=Evening(quay.now, home=False, told={}))
    step(quay)
    assert (quay.letters(), quay.queue()) == ((), [(branch, WAITING, None)])
    quay.office = office
    step(quay)
    assert quay.queue() == [(branch, ASKED, None)]


def test_what_she_does_not_do_is_left_and_the_next_goes_on(quay: Quay) -> None:
    first, second = quay.old("eins", waiting=1), quay.old("zwei")
    ask(quay)
    step(quay)
    quay.reads()
    step(quay, 200)  # Frei: Vielleicht fängt sie gleich an.
    assert quay.queue()[0] == (first, ASKED, None)
    step(quay, 100)
    assert quay.queue()[0] == (first, ASKED, None)
    step(quay, 30)
    assert quay.queue() == [(first, LEFT, None), (second, ASKED, None)]
    ask(quay, first)  # Noch einmal, dann zählt er wieder.
    assert quay.queue() == [(first, WAITING, None), (second, ASKED, None)]
    quay.git.catches_up(second)
    quay.git.catches_up(first)
    step(quay)
    assert (len(quay.letters()), quay.queue()) == (1, [])  # Die ungelesene Bitte ist wieder weg.


STANDS_STILL = [
    {"untouched": ("1",)},
    {"terminal": Terminal("k-a", False, NOON, marked="m-1")},
]


@pytest.mark.parametrize("values", STANDS_STILL)
def test_who_stands_still_after_reading_it_does_not_hold_up_the_others(
    quay: Quay, values: dict[str, Any]
) -> None:
    quay.comes("g", "Grafik")
    first, second = quay.old("eins", waiting=1), quay.old("zwei", "Grafik")
    ask(quay)
    step(quay)
    quay.reads()
    quay.set("a", **values)
    step(quay, 130)
    step(quay, 110)
    assert quay.queue() == [(first, ASKED, None), (second, WAITING, None)]
    step(quay, 20)
    assert quay.queue() == [(first, LEFT, None), (second, ASKED, None)]


@pytest.mark.parametrize("values", STANDS_STILL)
def test_who_stands_still_is_not_asked_before_she_goes_on(
    quay: Quay, values: dict[str, Any]
) -> None:
    quay.comes("g", "Grafik")
    first, second = quay.old("eins", waiting=1), quay.old("zwei", "Grafik")
    ask(quay)
    quay.set("a", **values)
    step(quay)
    assert quay.queue() == [(first, WAITING, "nicht_frei"), (second, ASKED, None)]
    quay.git.catches_up(second)
    quay.set("a", untouched=(), terminal=None)
    step(quay)
    assert quay.queue() == [(first, ASKED, None)]


def test_who_works_on_after_a_short_break_keeps_it(quay: Quay) -> None:
    """Sie fragte den Nutzer etwas und macht nach seiner Antwort weiter: Zwei, die zugleich
    aufholen, stießen oft zusammen."""
    quay.comes("g", "Grafik")
    first, second = quay.old("eins", waiting=1), quay.old("zwei", "Grafik")
    quay.board.take("hafen", quay.add("Eigene"), quay.actor("a"))  # Die hatte sie schon.
    ask(quay)
    step(quay)
    quay.reads()
    quay.works()
    step(quay, 180)
    for _ in range(2):
        quay.is_free()
        step(quay)
        step(quay, 30)
        quay.works()
        step(quay)
        step(quay, 200)
        assert quay.queue() == [(first, ASKED, None), (second, WAITING, None)]
    assert quay.letters("g") == ()
    quay.is_free()
    step(quay)
    step(quay, 110)
    assert quay.queue()[0] == (first, ASKED, None)  # Die zwei Minuten zählen von vorn.
    step(quay, 20)
    assert quay.queue() == [(first, LEFT, None), (second, ASKED, None)]


def test_who_goes_on_to_another_card_is_done_with_it(quay: Quay) -> None:
    first, second = quay.old("eins", waiting=1), quay.old("zwei", "Grafik")
    quay.comes("g", "Grafik")
    ask(quay)
    step(quay)
    quay.reads()
    quay.works()
    step(quay, 130)
    quay.is_free()
    step(quay)
    quay.board.take("hafen", quay.add("Neue"), quay.actor("a"))
    quay.works()
    step(quay)
    assert quay.queue() == [(first, LEFT, None), (second, ASKED, None)]


def test_what_is_already_taken_needs_nobody(quay: Quay) -> None:
    """Der lokale Hauptbranch weiß davon vielleicht noch nichts."""
    first, second = quay.old("eins", waiting=1), quay.old("zwei")
    gone = quay.old("drei", taken=True)
    with pytest.raises(NothingBehindError):
        ask(quay, gone)
    ask(quay)
    step(quay)
    quay.git.lines[first].taken = quay.git.lines[second].taken = True
    step(quay)
    assert (quay.letters(), quay.queue()) == ((), [])


def test_what_was_left_vanishes_once_it_has_caught_up(quay: Quay) -> None:
    branch = quay.old("eins")
    ask(quay)
    step(quay)
    quay.reads()
    quay.set("a", condition=Condition.AWAY)
    step(quay)
    assert quay.queue() == [(branch, LEFT, None)]
    quay.git.catches_up(branch)
    step(quay)
    assert quay.queue() == []


def test_a_branch_that_is_gone_needs_nothing(quay: Quay) -> None:
    first, second = quay.old("eins", waiting=1), quay.old("zwei")
    ask(quay)
    step(quay)
    del quay.git.lines[first], quay.git.lines[second]
    quay.reads()
    step(quay)
    step(quay, 200)
    assert quay.queue() == []


@pytest.mark.parametrize("values", [{"condition": Condition.AWAY}, {"pause": Pause.STOPPED}])
def test_who_goes_before_reading_it_is_not_waited_for(quay: Quay, values: dict[str, Any]) -> None:
    branch = quay.old("kran")
    ask(quay)
    step(quay)
    quay.set("a", **values)
    quay.git.lands("Zugleich", "a")  # Auch wenn sich in derselben Runde etwas bewegt.
    step(quay)
    assert quay.letters() == ()
    [turn] = quay.turns()
    assert (turn.branch, turn.stage, turn.who) == (branch, WAITING, "Spiel")  # Nicht ihr Name.
    quay.comes("b")
    step(quay)
    assert (len(quay.letters("b")), quay.queue()) == (1, [(branch, ASKED, None)])


def test_who_never_reads_it_is_asked_once(quay: Quay) -> None:
    branch = quay.old("kran")
    ask(quay)
    step(quay)
    step(quay, 200)
    assert (quay.letters(), quay.queue()) == ((), [(branch, LEFT, None)])


def test_it_was_read_just_when_it_should_come_back(quay: Quay) -> None:
    branch = quay.old("kran")
    ask(quay)
    step(quay)
    quay.post.broken.add("k-a")
    quay.set("a", pause=Pause.STOPPED)
    step(quay)
    assert quay.queue() == [(branch, ASKED, None)]
    quay.catching.stop("hafen")
    assert quay.queue() == []


def test_the_user_ends_it_or_takes_one_back(quay: Quay) -> None:
    first, second = quay.old("eins", waiting=1), quay.old("zwei")
    ask(quay)
    step(quay)
    [letter] = quay.letters()
    quay.catching.withdrawn("a", "andere")
    quay.commands.withdraw("a", letter.id)
    quay.catching.withdrawn("a", letter.id)
    assert quay.queue() == [(second, WAITING, None)]
    step(quay)
    assert len(quay.letters()) == 1
    quay.catching.stop("hafen")
    assert (quay.letters(), quay.queue()) == ((), [])
    ask(quay, first)
    step(quay)
    quay.reads()
    quay.catching.stop("hafen")  # Was gelesen ist, bleibt gelesen.
    assert (len(quay.letters()), quay.queue()) == (1, [])


def test_what_fails_comes_with_the_next_round(quay: Quay) -> None:
    branch = quay.old("kran")
    ask(quay)
    quay.git.broken = True
    step(quay)
    quay.git.broken = False
    quay.post.broken.add("k-a")
    step(quay)
    assert quay.queue() == [(branch, WAITING, "nicht_frei")]
    quay.post.broken.clear()
    step(quay)
    assert quay.queue() == [(branch, ASKED, None)]
    quay.git.catches_up(branch)
    quay.git.broken = True
    step(quay)
    assert quay.queue() == [(branch, ASKED, None)]
    quay.git.broken = False
    quay.git.headless = True
    quay.git.lands("Neu", "a")
    step(quay)
    assert quay.queue() == []


def test_git_moves_on_while_nobody_is_there(quay: Quay) -> None:
    quay.old("bild", "Grafik")
    ask(quay)
    step(quay)
    quay.git.headless = True
    quay.comes("g", "Grafik")
    step(quay)
    assert (quay.letters("g"), quay.queue()) == ((), [])


def test_who_caught_up_unasked_is_not_asked(quay: Quay) -> None:
    branch = quay.old("kran")
    ask(quay)
    quay.git.catches_up(branch)
    step(quay)
    assert (quay.letters(), quay.queue()) == ((), [])


def test_cards_count_through_others_and_only_open_ones(quay: Quay) -> None:
    first = quay.add("Eins")
    second = quay.add(texts=Texts("Zwei", needs=(first,)))
    third = quay.add(texts=Texts("Drei", needs=(second, first)))
    quay.add(texts=Texts("Idee", needs=(third,)), column=Column.IDEAS)
    done = finished(quay, "Fertig")
    finished(quay, "Darauf gebaut", done)
    quay.add(texts=Texts("Offen", needs=(done,)))
    waiting = cards_waiting(quay.board.look("hafen").contents)
    assert waiting == {first: 3, second: 2, third: 1, done: 1}


def finished(quay: Quay, title: str, *needs: int) -> int:
    number = quay.add(texts=Texts(title, needs=needs))
    quay.board.take("hafen", number, quay.actor("a"))
    quay.board.submit("hafen", number, quay.actor("a"))
    quay.board.approve("hafen", number, USER)
    return number
