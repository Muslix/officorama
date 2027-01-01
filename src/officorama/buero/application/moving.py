"""Aufs Board holen, was in `AUFGABEN.md` und `BRETT.md` steht (docs/spec.md, Abschnitt 3.13).

Ins Projekt schreibt dabei nur eine Sitzung: Das Büro bereitet ihr die Nachricht vor.
"""

import asyncio
import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.board.application.board import Arrival, Before, Board
from officorama.board.domain.backups import Occasion
from officorama.board.domain.knowledge import Found
from officorama.board.domain.refusals import BoardError, Reason, RefusedError
from officorama.buero.application.taking_over import in_files
from officorama.buero.domain.moving import Move, Wishes, move
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Office, Offices, People, Teams
from officorama.buero.domain.returning import as_reference
from officorama.buero.domain.roles import built_in
from officorama.buero.ports.moving import Sheets
from officorama.buero.ports.safety import Guard
from officorama.shared.language import Sentence, sentence, speaking, together
from officorama.team.application.sheet import TaskSheet
from officorama.team.domain.inventory import take_stock

NAMED = 3
"""So viele Einträge nennt der Satz darüber, was zu lang war. Die anderen zählt er."""


@dataclass(frozen=True, slots=True)
class Prepared:
    """Eine Nachricht an die Leitung und die Datei, die dazugehört."""

    letter: str
    sheet: str


@dataclass(frozen=True, slots=True)
class Seen:
    """Worauf sich eine Vorschau bezieht: Übernommen wird nur, was der Nutzer gesehen hat."""

    checksum: str
    change: int


@dataclass(frozen=True, slots=True)
class MovePreview:
    move: Move
    seen: Seen
    insights: tuple[Found, ...] = ()
    """Kommt ins Wissen: Zettel aus `BRETT.md` und was in `AUFGABEN.md` als entschieden steht."""


@dataclass(frozen=True, slots=True)
class MovedIn:
    letter: Prepared | None
    """`None`, wo es nur eine `BRETT.md` gibt, denn an ihr muss niemand etwas ändern."""
    missing: Sentence | None = None
    """Was vom Wissen nicht mitkam und warum, obwohl der Rest schon da ist."""


class Moving:
    def __init__(
        self,
        board: Board,
        sheets: Sheets,
        guard: Guard,
        *,
        offices: Callable[[], Offices],
        people: Callable[[], People],
        teams: Callable[[], Teams],
        changed: Callable[[], None],
        now: Callable[[], datetime],
    ) -> None:
        self._board = board
        self._sheets = sheets
        self._guard = guard
        self._offices = offices
        self._people = people
        self._teams = teams
        self._changed = changed
        self._now = now

    async def preview(self, office: str, wishes: Wishes) -> MovePreview:
        return await asyncio.to_thread(self._preview, self._known(office), wishes)

    async def move_in(self, office: str, wishes: Wishes, seen: Seen) -> MovedIn:
        """Vorher entsteht eine Sicherung."""
        found = self._known(office)
        try:
            return await asyncio.to_thread(self._move_in, found, wishes, seen)
        finally:  # Auch wenn danach etwas scheitert, können die Aufgaben schon am Board hängen.
            self._changed()

    async def letter(self, office: str) -> Prepared:
        """Noch einmal die Nachricht, mit der die Leitung es im Projekt nachzieht."""
        return await asyncio.to_thread(self._letter, self._known(office))

    def _preview(self, office: Office, wishes: Wishes) -> MovePreview:
        sheet, insights = self._read(office)
        if sheet is None:
            return MovePreview(Move(), Seen("", self._board.look(office.id).change), insights)
        before = self._board.before_move(office.id)
        planned = self._planned(office, sheet, before, wishes)
        return MovePreview(planned, Seen(_checksum(sheet.text), before.change), insights)

    def _move_in(self, office: Office, wishes: Wishes, seen: Seen) -> MovedIn:
        sheet, insights = self._read(office)
        if (_checksum(sheet.text) if sheet else "") != seen.checksum:
            raise RefusedError(Reason.SHEET_CHANGED)
        if sheet is None:
            return MovedIn(None, self._learn(office, insights))
        self._move_sheet(office, sheet, wishes, seen)
        # Danach und für sich: Kommt es nicht dazu, bietet das schwarze Brett es weiter an.
        try:
            missing = self._learn(office, insights)
        except BoardError as error:
            missing = sentence("move.knowledge_missing", problem=error.problem)
        return MovedIn(self._letter(office), missing)

    def _learn(self, office: Office, insights: Sequence[Found]) -> Sentence | None:
        """Liefert, was dafür zu lang ist."""
        left = self._board.knowledge.take_over(office.id, insights).left
        titles = together(
            (sentence("figure.quoted", word=title) for title in left[:NAMED]), "source.comma"
        )
        if titles is None:
            return None
        if len(left) > NAMED:
            titles = sentence("move.too_long_more", titles=titles, count=len(left) - NAMED)
        return sentence("move.too_long", titles=titles)

    def _move_sheet(self, office: Office, sheet: TaskSheet, wishes: Wishes, seen: Seen) -> None:
        # Gleich hier: Sonst entstünde für nichts eine Sicherung. Es gilt, was `Board` noch einmal
        # prüft.
        if self._board.before_move(office.id).change != seen.change:
            raise RefusedError(Reason.MOVED_ON)
        keeping = self._guard.keeping
        if keeping.vault.begun():  # Ohne `board.db` gibt es noch nichts zu sichern.
            keeping.save(Occasion.MOVE)

        def arrive(before: Before) -> tuple[Arrival, str]:
            planned = self._planned(office, sheet, before, wishes)
            return planned.arrival, as_reference(planned.stays, office.language)

        self._board.move_in(office.id, seen.change, sheet.text, arrive)

    def _letter(self, office: Office) -> Prepared:
        rest = self._board.left_in_file(office.id)
        return Prepared(speaking(office.language)(sentence("to_session.there")), rest)

    def _planned(self, office: Office, sheet: TaskSheet, before: Before, wishes: Wishes) -> Move:
        here = [person for person in self._people() if person.office == office.id]
        crew = crew_of(office, self._teams().get(office.id))
        # In einer alten Tabelle können Rollen stehen, die das Büro hier nicht mehr vorschlägt.
        crew = crew.including(built_in(office.roles.language))
        roles = [row.role for row in crew.rows]
        stock = take_stock(sheet.text, sheet.changed)
        return move(stock, before, here, roles, wishes, office.language)

    def _read(self, office: Office) -> tuple[TaskSheet | None, tuple[Found, ...]]:
        """Was im Projekt steht: die Aufgaben, und was davon noch nicht im Wissen ist."""
        sheet, team = self._sheets.read(office.folder), self._teams().get(office.id)
        known = {each.origin for each in self._board.look(office.id).contents.insights.values()}
        found = in_files(team.leftover, self._now()) if team else ()
        insights = tuple(each for each in found if each.origin not in known)
        if sheet is None and not insights:
            raise RefusedError(Reason.NO_SHEET)
        return sheet, insights

    def _known(self, office: str) -> Office:
        found = next((each for each in self._offices() if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        if not found.found:
            raise NoFolderError
        return found


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]
