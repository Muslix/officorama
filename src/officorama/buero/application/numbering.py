"""Zahlen über fertige Karten und Änderungen am Ablauf, für den Nutzer (docs/spec.md, Abschnitt 7).

Was in den Dateien von früher steht, liest hier nur mit: Übernommen wird es auf Knopfdruck, und die
Dateien bleiben, wie sie sind (docs/adr/0053-zahlen-und-aenderungen.md).
"""

from collections.abc import Callable
from dataclasses import dataclass

from officorama.board.application.board import Board
from officorama.board.application.measuring import Measuring, Numbers
from officorama.board.application.meeting import Meetings
from officorama.buero.application.boards import Boards
from officorama.buero.domain.former import filed_changes, filed_rounds
from officorama.buero.domain.readings import Teams
from officorama.team.domain.team import Former


@dataclass(frozen=True, slots=True)
class Seen:
    numbers: Numbers
    in_files: int
    """So viele Meetings und Änderungen aus den Dateien fehlen am Board noch oder sind dort
    älter."""


class Numbering:
    def __init__(self, boards: Boards, teams: Callable[[], Teams]) -> None:
        self._boards = boards
        self._teams = teams

    async def look(self, office: str) -> Seen:
        return await self._boards.look(office, self._seen(office))

    async def change(self, office: str, step: Callable[[Measuring], object]) -> Seen:
        """Danach steht alles neu da: Ein Fall ändert Zahlen und Urteil."""
        seen = self._seen(office)

        def then_look(board: Board) -> Seen:
            step(board.numbers)
            return seen(board)

        return await self._boards.change(office, then_look)

    async def decide(self, office: str, step: Callable[[Meetings], object]) -> Seen:
        """Der Nutzer sagt, was mit einer Änderung aus einem Meeting ist."""
        seen = self._seen(office)

        def then_look(board: Board) -> Seen:
            step(board.meetings)
            return seen(board)

        return await self._boards.change(office, then_look)

    async def take_over(self, office: str) -> Seen:
        former = self._former(office)
        rows, rounds = filed_changes(former), filed_rounds(former)
        return await self.change(office, lambda numbers: numbers.take_over(office, rows, rounds))

    def _seen(self, office: str) -> Callable[[Board], Seen]:
        def seen(board: Board) -> Seen:
            former = self._former(office)
            left = board.numbers.still_in_files(office, filed_changes(former), filed_rounds(former))
            return Seen(board.numbers.look(office), left)

        return seen

    def _former(self, office: str) -> Former:
        team = self._teams().get(office)
        return team.former if team else Former()
