"""Welche geprüften Karten noch auf den Hauptbranch müssen, und wie sie zurückgehen (ADR 0065)."""

from collections.abc import Collection
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.counting import Counting
from officorama.board.application.landing import LandingCards
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import THE_OFFICE, USER, Actor, Meant
from officorama.board.domain.card import Column, Priority
from officorama.board.domain.dispatch import Ready, fits
from officorama.board.domain.history import What
from officorama.board.domain.landing import Landing, Landings
from tests.unit.boards import ART, FOR_GAME, GAME, LEAD, SECOND_GAME, Desk
from tests.unit.language import german

WHY = "Hol main herein und löse den Konflikt. Dateien: kran.gd"


class Pier:
    def __init__(self, folder: Path) -> None:
        self.desk = Desk(folder)
        self.cards: LandingCards = self.desk.board.landing

    @property
    def now(self) -> Landings:
        return self.cards.look("hafen")

    @property
    def waiting(self) -> list[int]:
        return [each.number for each in self.now.waiting]

    @property
    def returned(self) -> list[int]:
        return [each.number for each in self.now.returned]

    def checked(self, priority: Priority = Priority.NORMAL) -> int:
        number = self.desk.in_column(Column.DONE)
        self.desk.board.prioritise("hafen", number, priority, USER)
        return number

    def landing(self, number: int) -> Landing:
        found = (*self.now.waiting, *self.now.returned)
        return next(each for each in found if each.number == number)

    def bounce(self, number: int, to: Meant = FOR_GAME) -> bool:
        return self.cards.bounce("hafen", self.landing(number), WHY, to)

    def again(self, number: int, last: Column = Column.CHECKING) -> None:
        """Der Baumeister bringt sie wieder."""
        for step in (Column.RUNNING, Column.CHECKING, Column.DONE):
            self.desk.board.move("hafen", number, step, USER if step is Column.DONE else GAME)
            if step is last:
                return

    def ready(self, number: int) -> Ready:
        cards = Counting(BoardFile(self.desk.folder)).tallies()["hafen"].dispatch.ready
        return next(card for card in cards if card.number == number)


@pytest.fixture
def pier(tmp_path: Path) -> Pier:
    return Pier(tmp_path)


def test_without_a_board_nothing_waits(pier: Pier) -> None:
    assert pier.now == Landings()


def test_urgent_first_then_who_waits_longest(pier: Pier) -> None:
    low = pier.checked(Priority.LOW)
    first, second = pier.checked(), pier.checked()
    urgent = pier.checked(Priority.URGENT)
    pier.desk.in_column(Column.CHECKING)
    assert pier.waiting == [urgent, first, second, low]
    # Das Alter zählt ab dem „gut“, nicht ab der Nummer.
    pier.desk.board.move("hafen", first, Column.NEXT, USER, reason="Er kippt")
    pier.again(first, Column.DONE)
    assert pier.waiting == [urgent, second, first, low]


def test_only_what_is_still_to_come(pier: Pier) -> None:
    merged, hidden, open_again = pier.checked(), pier.checked(), pier.checked()
    pier.desk.board.merged("hafen", merged, "abc", USER)
    pier.desk.board.hide_card("hafen", hidden, USER)
    pier.desk.board.move("hafen", open_again, Column.NEXT, USER, reason="Er kippt")
    assert pier.now == Landings()


def test_it_goes_back_with_everything_the_builder_needs(pier: Pier) -> None:
    number = pier.checked()
    assert pier.bounce(number)
    card, entry = pier.desk.card(number), pier.desk.detail(number).entries[-1]
    assert (card.column, card.meant_for) == (Column.NEXT, FOR_GAME)
    assert (entry.what, entry.who, entry.text) == (What.BOUNCED, THE_OFFICE, WHY)
    assert pier.now == Landings()
    ready = pier.ready(number)
    assert (ready.bounced, ready.troubled) == (WHY, False)
    pier.again(number, Column.RUNNING)
    pier.desk.board.move("hafen", number, Column.NEXT, USER)
    assert pier.ready(number).bounced == ""


def test_what_someone_else_decided_meanwhile_wins(pier: Pier) -> None:
    number = pier.checked()
    before = pier.landing(number)
    pier.desk.board.move("hafen", number, Column.NEXT, USER, reason="Er kippt")
    history = pier.desk.history(number)
    assert not pier.cards.bounce("hafen", before, WHY, FOR_GAME)
    assert not pier.cards.check_again("hafen", before, WHY)
    assert not pier.cards.still_good("hafen", before, WHY)
    assert pier.desk.history(number) == history
    pier.again(number, Column.DONE)
    assert not pier.cards.bounce("hafen", before, WHY, FOR_GAME), "das „gut“ ist ein neues"


def test_a_new_title_does_not_stop_it(pier: Pier) -> None:
    number = pier.checked()
    before = pier.landing(number)
    pier.desk.board.prioritise("hafen", number, Priority.LOW, USER)
    assert pier.cards.bounce("hafen", before, WHY, FOR_GAME)
    assert pier.desk.card(number).priority is Priority.LOW


def test_the_good_of_before_can_still_count(pier: Pier) -> None:
    number = pier.checked()
    pier.bounce(number)
    pier.again(number)
    assert (pier.waiting, pier.returned) == ([], [number])
    assert pier.cards.still_good("hafen", pier.landing(number), "Nur main kam herein.")
    assert pier.desk.card(number).column is Column.DONE
    assert (pier.waiting, pier.landing(number).failed) == ([number], 1)


def test_the_second_time_nothing_happens_by_itself_any_more(pier: Pier) -> None:
    number = pier.checked()
    for _ in range(2):
        pier.bounce(number)
        pier.again(number, Column.DONE)
    assert pier.landing(number).given_up
    pier.bounce(number)
    pier.again(number)
    assert pier.returned == []
    pier.desk.board.move("hafen", number, Column.DONE, USER)
    pier.desk.board.merged("hafen", number, "abc", USER)
    pier.desk.board.move("hafen", number, Column.NEXT, USER, reason="Er kippt")
    pier.again(number, Column.DONE)
    assert pier.landing(number).failed == 0, "einmal zusammengeführt beginnt es von vorn"


def test_what_went_on_is_checked_again(pier: Pier) -> None:
    number = pier.checked()
    assert pier.cards.check_again("hafen", pier.landing(number), "Es kam etwas dazu.")
    assert pier.desk.card(number).column is Column.CHECKING
    assert pier.desk.history(number)[-1] is What.CHECK_AGAIN
    assert pier.now == Landings(), "das „gut“ von vorhin gilt nicht mehr"
    assert pier.ready(number).checking


def test_whoever_waited_for_it_is_free_when_it_is_good_again(pier: Pier) -> None:
    number = pier.checked()
    pier.bounce(number)
    pier.again(number)
    waits = pier.desk.add("Wartet", needs=(number,))
    pier.cards.still_good("hafen", pier.landing(number), "Nur main kam herein.")
    assert pier.desk.history(waits)[-1] is What.FREED


@pytest.mark.parametrize(
    ("actor", "crew", "goes"),
    [
        (GAME, (GAME, SECOND_GAME), True),
        (SECOND_GAME, (GAME, SECOND_GAME), False),
        (SECOND_GAME, (SECOND_GAME, ART), True),
        (ART, (SECOND_GAME, ART), False),
    ],
)
def test_who_built_it_goes_first_and_if_gone_the_role(
    pier: Pier, actor: Actor, crew: Collection[Actor], goes: bool
) -> None:
    number = pier.checked()
    pier.bounce(number)
    assert fits(pier.ready(number), actor, crew, ()) is goes


def test_the_lead_gets_it_whoever_built_it(pier: Pier) -> None:
    number = pier.checked()
    pier.bounce(number, Meant("Leitung"))
    assert fits(pier.ready(number), LEAD, (LEAD, GAME), ())
    assert not fits(pier.ready(number), GAME, (LEAD, GAME), ())


def test_given_to_somebody_else_it_is_like_any_other(pier: Pier) -> None:
    number = pier.checked()
    pier.bounce(number)
    pier.desk.board.assign("hafen", number, Meant("Grafik"), USER)
    assert pier.ready(number).bounced == ""


def test_a_session_reads_why_at_the_card(pier: Pier) -> None:
    number = pier.checked()
    pier.bounce(number)
    tools = ToolDesk(pier.desk.board, "hafen", GAME, german, pier.desk.clock)
    assert f"nicht zusammengeführt: {WHY}" in tools.card(number)
