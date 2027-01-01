"""Ob sich die Meetings eines Büros lohnen (Spec 6). Seltener tagt es nur, wenn der Nutzer den
Rhythmus umstellt: Hier entsteht nur der Vorschlag."""

from collections.abc import Callable
from dataclasses import dataclass

from officorama.board.application.board import Board
from officorama.board.domain.actors import USER
from officorama.board.domain.meetings import Meeting
from officorama.board.domain.worth import Worth
from officorama.buero.application.boards import Boards
from officorama.buero.domain.readings import Offices
from officorama.buero.domain.rhythm import Rhythm, rarer


@dataclass(frozen=True, slots=True)
class Weighed:
    last: Meeting | None
    """Das letzte gehaltene am Board."""
    worth: Worth | None
    """Die letzten vollen drei."""
    rarer: Rhythm | None = None
    """So selten schlägt das Büro vor zu tagen; `None`: Es schlägt nichts vor."""


class Weighing:
    def __init__(self, boards: Boards, offices: Callable[[], Offices]) -> None:
        self._boards = boards
        self._offices = offices

    async def look(self, office: str) -> Weighed:
        return await self._boards.look(office, lambda board: self._weighed(board, office))

    async def keep_pace(self, office: str, number: int) -> Weighed:
        """Der Nutzer lehnt den Vorschlag nach dem Meeting `number` ab."""

        def step(board: Board) -> Weighed:
            board.meetings.keep_pace(office, number, USER)
            return self._weighed(board, office)

        return await self._boards.change(office, step)

    def _weighed(self, board: Board, office: str) -> Weighed:
        last, worth = board.meetings.worth(office)
        now = next((each.meetings for each in self._offices() if each.id == office), None)
        # Was in einem anderen Rhythmus war, sagt nichts über den von heute. So kommt nach einem Ja
        # auch nicht gleich der nächste Vorschlag.
        fits = worth and all(each.rhythm == now for each in worth.rounds)
        if not (worth and now and fits and worth.in_vain) or worth.is_declined:
            return Weighed(last, worth)
        return Weighed(last, worth, rarer(now, worth.apart))
