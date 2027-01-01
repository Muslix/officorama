"""Bringt ans Board, ob der Nutzer der Leitung überlässt, was nach einem Meeting gelten soll
(docs/adr/0077-meeting-mit-moderator.md). Dort entscheidet sie, auch wenn das Büro zu ist.
"""

import logging
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.tally import EMPTY
from officorama.buero.domain.readings import Office, Offices
from officorama.buero.domain.state import Readings
from officorama.buero.ports.attachments import Attachments

logger = logging.getLogger(__name__)

SETTLES = timedelta(seconds=30)
"""So lange zählt nach einem Klick nur er: Eine Lesung der Büros kann noch von davor sein."""


class Entrusting:
    def __init__(
        self,
        board: Board,
        attachments: Attachments,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._board = board
        self._attachments = attachments
        self._readings = readings
        self._now = now
        self._lock = Lock()
        """Der Nutzer stellt um, während `tend` läuft."""
        self._chosen: dict[str, tuple[bool, datetime]] = {}
        """Was er je Büro zuletzt wählte, und wann."""

    def tend(self) -> bool:
        """Eine Runde. `True`, wenn sich am Board etwas geändert hat. Zu tun gibt es nur etwas, wenn
        die Einstellung nicht von hier kam oder `board.db` neu ist."""
        with self._lock:
            readings, changed = self._readings(), False
            try:
                for office in readings.offices if readings.boards is not None else ():
                    chosen = self._chosen.get(office.id)
                    fresh = chosen is not None and self._now() - chosen[1] < SETTLES
                    wanted = chosen[0] if chosen and fresh else office.lead_decides
                    changed |= self._note(office.id, readings, lead_decides=wanted)
            except BoardError:
                logger.warning("Wer nach dem Meeting entscheidet: Das Board ist nicht zu ändern")
            return changed

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        """Gilt am Board, bevor es in den Einstellungen steht: Schaltet der Nutzer es aus,
        entscheidet die Leitung danach nichts mehr. Geht es dort oder in den Einstellungen nicht,
        bleibt alles, wie es war. Wirft `BoardError` und wie `Attachments`."""
        at_board: list[bool] = []
        """Was hier am Board neu geschrieben wurde."""

        def first_at_board(place: Office) -> Office:
            wanted = change(place)
            if self._note(office, self._readings(), lead_decides=wanted.lead_decides):
                at_board.append(wanted.lead_decides)
            self._chosen[office] = wanted.lead_decides, self._now()
            return wanted

        with self._lock:
            before = self._chosen.get(office)
            try:
                self._attachments.change(office, first_at_board)
            except Exception:
                self._chosen.pop(office, None)
                if before:
                    self._chosen[office] = before
                for written in at_board:
                    with suppress(BoardError):  # Dann holt es `tend` nach.
                        self._board.meetings.entrust(office, lead_decides=not written)
                raise

    def read_in(self, offices: Offices) -> None:
        """Eine Datei brachte die Wahl mit, oder eine Wahl von eben gilt nicht mehr. `offices` ist,
        was jetzt gespeichert ist."""
        with self._lock:
            self._chosen = {each.id: (each.lead_decides, self._now()) for each in offices}
        self.tend()

    def _note(self, office: str, readings: Readings, *, lead_decides: bool) -> bool:
        """Von selbst entsteht hier kein Board. Wurde noch keines gelesen, etwa gleich nach dem
        Start, zählt das nicht als keines."""
        if readings.boards is not None and not readings.at_board.get(office, EMPTY).change:
            return False
        return self._board.meetings.entrust(office, lead_decides=lead_decides)
