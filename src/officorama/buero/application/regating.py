"""Sagt wer an einer Karte arbeitet, wenn sie nicht mehr freigegeben ist, und auch, wenn sie es
wieder ist (docs/adr/0087-nur-diese-antwort.md)."""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.application.gating import notice_letter
from officorama.board.domain.gate_notices import Notice
from officorama.board.domain.refusals import BoardError
from officorama.buero.application.commands import Commands
from officorama.buero.domain.readings import Condition, Office
from officorama.buero.domain.replying import can_be_told
from officorama.buero.domain.state import Readings
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import speaking
from officorama.steuerung.domain.post import NotSteerableError

logger = logging.getLogger(__name__)

TRY_AGAIN = timedelta(minutes=1)
"""So lange versucht es das Büro bei niemandem noch einmal, dem es eben nicht schreiben konnte."""


class Regating:
    """Erst die Nachricht, dann der Eintrag am Board: Endet das Programm genau dazwischen, liest er
    es zweimal. Umgekehrt erführe er es nie."""

    def __init__(
        self,
        board: Board,
        commands: Commands,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._board = board
        self._commands = commands
        self._readings = readings
        self._now = now
        self._lock = Lock()
        """Der Klick des Nutzers und die nächste Runde schreiben nicht beide."""
        self._unheard: dict[str, datetime] = {}
        """Wem sich zuletzt nicht schreiben ließ und wann."""
        self._written: list[tuple[str, Notice, datetime]] = []
        """Was wann hinausging und am Board noch nicht steht. Erst wenn es dort steht, ist zu sagen,
        was noch fehlt."""

    def tend(self) -> bool:
        """Eine Runde. `True`, wenn sich am Board etwas geändert hat."""
        readings, changed = self._readings(), False
        for office in readings.offices:
            board = readings.at_board.get(office.id)
            if (board and board.notices) or any(each == office.id for each, *_ in self._written):
                changed |= self._tell(office, readings)
        return changed

    def deliver(self, office: str) -> None:
        """Gleich nach dem Klick. Klappt es nicht, versucht es die nächste Runde."""
        readings = self._readings()
        for place in readings.offices:
            if place.id == office:
                self._tell(place, readings)

    def _tell(self, office: Office, readings: Readings) -> bool:
        changed = False
        with self._lock:
            try:
                changed = self._note(office.id)
                # Das Board und nicht der Stand: Der hinkt nach.
                for notice in self._board.gating.pending(office.id):
                    if self._reaches(office, notice, readings):
                        changed |= self._note(office.id)
            except BoardError:
                logger.warning("Freigaben melden: Das Board ist gerade nicht zu beschreiben")
        return changed

    def _note(self, office: str) -> bool:
        """Trägt ein, was hinausging. `True`, wenn es etwas gab."""
        mine = [each for each in self._written if each[0] == office]
        for each in mine:
            _, notice, at = each
            self._board.gating.told(office, notice, at)
            self._written.remove(each)
        return bool(mine)

    def _reaches(self, office: Office, notice: Notice, readings: Readings) -> bool:
        person = next((each for each in readings.people if each.id == notice.to.id), None)
        if person is None or person.condition is Condition.AWAY or not can_be_told(person):
            return False
        now = self._now()
        if now - self._unheard.get(person.id, now - TRY_AGAIN) < TRY_AGAIN:
            return False
        try:
            self._commands.write(person.id, speaking(office.language)(notice_letter(notice)))
        except NotSteerableError, UnknownPersonError, OSError:
            self._unheard[person.id] = now
            return False
        self._written.append((office.id, notice, now))
        return True
