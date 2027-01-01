"""Karten und Fragen der Büros, die gerade offen sind (docs/spec.md, Abschnitt 3.9)."""

import asyncio
from collections.abc import Callable, Iterable
from datetime import datetime

from officorama.board.application.board import Board
from officorama.board.application.knowledge import TakenOver
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Question
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.buero.application.taking_over import in_files
from officorama.buero.domain.offices import UnknownOfficeError, spoken_in
from officorama.buero.domain.readings import Offices, Person, Teams
from officorama.buero.domain.receiving import only_examiner
from officorama.shared.language import Language


class Boards:
    def __init__(
        self,
        board: Board,
        offices: Callable[[], Offices],
        changed: Callable[[], None],
        deliver: Callable[[str, int], None],
        teams: Callable[[], Teams],
        now: Callable[[], datetime],
        people: Callable[[], Iterable[Person]],
    ) -> None:
        """`deliver` stellt in einem Büro die Antwort auf diese Frage zu. `teams` ist, was in den
        Dateien der Projekte steht."""
        self._board = board
        self._offices = offices
        self._deliver = deliver
        self._teams = teams
        self._now = now
        self._people = people
        self._changed = changed
        """Damit der Stand es gleich zeigt und nicht erst nach der nächsten Lesung."""

    def name_of(self, office: str) -> str:
        for each in self._offices():
            if each.id == office:
                return each.name
        raise UnknownOfficeError

    def language_of(self, office: str) -> Language:
        return spoken_in(self._offices(), office)

    def meant(self, name: str, person: str | None) -> Meant:
        """Für wen eine Karte sein soll. Welche Rolle eine Person hat, weiß nur das Büro: Der Prüfer
        kann heißen, wie er will."""
        meant = Meant(name, person)
        if only_examiner(meant, self._people()):
            raise RefusedError(Reason.EXAMINER)
        return meant

    async def look[T](self, office: str, view: Callable[[Board], T]) -> T:
        """In einem eigenen Thread: Die Datenbank wartet manchmal auf eine Sitzung."""
        self.name_of(office)
        return await asyncio.to_thread(view, self._board)

    async def change[T](self, office: str, step: Callable[[Board], T]) -> T:
        result = await self.look(office, step)
        self._changed()
        return result

    async def take_over(self, office: str) -> TakenOver:
        """Holt ins Wissen, was noch in `BRETT.md` und `AUFGABEN.md` steht. Die Dateien bleiben."""
        team = self._teams().get(office)
        found = in_files(team.leftover, self._now()) if team else ()
        return await self.change(office, lambda board: board.knowledge.take_over(office, found))

    async def answer(
        self, office: str, number: int, answer: str, version: int, reason: str | None = None
    ) -> Question:
        """Der Nutzer antwortet, und wer die Antwort braucht, bekommt sie gleich, wenn er da ist
        (`Replying`). Mit `reason` wird daraus eine Entscheidung im Wissen."""

        def answered(board: Board) -> Question:
            is_new = board.answer(office, number, answer, version, USER, reason=reason)
            if is_new:
                self._deliver(office, number)
            return board.question(office, number)

        return await self.change(office, answered)
