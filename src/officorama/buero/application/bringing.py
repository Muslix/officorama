"""Die Arbeitsregeln aus den Dateien eines Teams aufs Board holen (docs/spec.md, Abschnitt 3.13).

Im Projekt ändert das Büro dabei nichts.
"""

import asyncio
import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from officorama.board.application.board import Board
from officorama.board.application.guiding import Wanted
from officorama.board.domain.guidelines import LONGEST
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.buero.domain.bringing import Offered, offered
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Office, Offices, Teams
from officorama.buero.ports.bringing import RuleSource
from officorama.team.domain.rule_files import READING, Beside, RuleFile, beside, passages


@dataclass(frozen=True, slots=True)
class RulesPreview:
    passages: tuple[Offered, ...]
    checksum: str
    """Übernommen wird nur, was der Nutzer gesehen hat."""
    room: int
    """So viele Regeln passen noch ans Board."""
    beside: Beside | None = None
    """Was in den Dateien außerdem steht und hier fehlt."""


class Bringing:
    def __init__(
        self,
        board: Board,
        source: RuleSource,
        *,
        offices: Callable[[], Offices],
        teams: Callable[[], Teams],
        changed: Callable[[], None],
    ) -> None:
        self._board = board
        self._source = source
        self._offices = offices
        self._teams = teams
        self._changed = changed

    async def preview(self, office: str) -> RulesPreview:
        return await asyncio.to_thread(self._preview, self._known(office))

    async def take(self, office: str, checksum: str, wanted: Sequence[Wanted]) -> int:
        """Liefert, wie viele jetzt neu gelten."""
        found = self._known(office)
        try:
            return await asyncio.to_thread(self._take, found, checksum, wanted)
        finally:
            self._changed()

    def _preview(self, office: Office) -> RulesPreview:
        files = self._read(office)
        crew = crew_of(office, self._teams().get(office.id))
        book = self._board.guidelines.look(office.id)
        taken = self._board.roles.look(office.id).rules
        roles = [row.role for row in crew.rows]
        found = offered(files, book, taken, roles)
        return RulesPreview(found, _checksum(files), book.room, beside(files))

    def _take(self, office: Office, checksum: str, wanted: Sequence[Wanted]) -> int:
        files = self._read(office)
        if _checksum(files) != checksum:
            raise RefusedError(Reason.RULES_CHANGED)
        seen = [each.key for each in passages(files, LONGEST)]
        return self._board.guidelines.take_over(office.id, wanted, seen, READING)

    def _read(self, office: Office) -> tuple[RuleFile, ...]:
        files = self._source.read(office.folder)
        if not passages(files, LONGEST):
            raise RefusedError(Reason.NO_RULES)
        return files

    def _known(self, office: str) -> Office:
        found = next((each for each in self._offices() if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        if not found.found:
            raise NoFolderError
        return found


def _checksum(files: Sequence[RuleFile]) -> str:
    whole = "\0".join(part for each in files for part in (each.name, each.text))
    return hashlib.sha256(whole.encode("utf-8", "surrogatepass")).hexdigest()[:16]
