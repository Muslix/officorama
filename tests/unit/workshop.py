"""Ein Board, an dem jeder Schritt in einer bestimmten Minute geschieht: für Tests der Zahlen."""

from datetime import datetime, timedelta
from pathlib import Path

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.measuring import Measuring
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.measuring import Figures, MeasuredCard
from officorama.board.domain.reforms import Judged
from officorama.board.domain.rules import Draft
from tests.unit.boards import FOR_GAME, GAME, LEAD, NOON

OFFICE = "hafen"
EXAMINER = Actor("p-pruefer", "Prüfer", "Prüfer")


def at(minute: float) -> datetime:
    return NOON + timedelta(minutes=minute)


class Workshop:
    def __init__(self, folder: Path) -> None:
        self.now = NOON
        self.store = BoardFile(folder)
        self.board = Board(self.store, lambda: self.now)

    @property
    def numbers(self) -> Measuring:
        return self.board.numbers

    def create(
        self,
        minute: float,
        title: str = "Kran",
        column: Column = Column.NEXT,
        meant_for: Meant = FOR_GAME,
    ) -> int:
        self.now = at(minute)
        return self.board.create(OFFICE, Draft(Texts(title), column, meant_for=meant_for), USER)

    def move(self, minute: float, number: int, column: Column, actor: Actor = GAME) -> None:
        self.now = at(minute)
        reason = "Fällt um." if column is Column.NEXT else ""
        self.board.move(OFFICE, number, column, actor, reason=reason)

    def finish(
        self, taken: float, done: float, *, reopened: int = 0, held: float | None = 0
    ) -> int:
        """Eine fertige Karte, auf Wunsch mehrmals wieder offen, und was das Büro an ihr maß."""
        number = self.create(taken - 10)
        self.move(taken, number, Column.RUNNING)
        step = (done - taken) / (3 * reopened + 2)
        for turn in range(reopened):
            begin = taken + 3 * turn * step
            self.move(begin + step, number, Column.CHECKING)
            self.move(begin + 2 * step, number, Column.NEXT, LEAD)
            self.move(begin + 3 * step, number, Column.RUNNING)
        self.move(done - step, number, Column.CHECKING)
        self.move(done, number, Column.DONE, LEAD)
        if held is not None:
            self.numbers.record(OFFICE, number, Figures(at(done), held=held))
        return number

    def cards(self) -> dict[int, MeasuredCard]:
        return {card.number: card for card in self.numbers.look(OFFICE).cards}

    def judged(self, number: int) -> Judged:
        found = self.numbers.look(OFFICE).reforms
        return next(each for each in found if each.reform.number == number)
