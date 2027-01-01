"""Sagt den Werkzeugen der Sitzungen, wer gerade welche Dateien ändert: Nimmt sich jemand selbst
eine Karte, liest er denselben Hinweis wie beim Zustellen (docs/adr/0091-dieselben-dateien.md)."""

from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta

from officorama.board.domain.same_files import Work
from officorama.buero.domain.same_files import work_in
from officorama.buero.domain.state import Readings
from officorama.buero.ports.steps import WorkNotes

AGAIN = timedelta(minutes=5)
"""Auch ohne Änderung steht es dann neu da: Daran ist zu sehen, dass das Büro noch offen ist."""


class Surveying:
    """Immer derselbe Thread ruft `look`."""

    def __init__(
        self, readings: Callable[[], Readings], notes: WorkNotes, now: Callable[[], datetime]
    ) -> None:
        self._readings = readings
        self._notes = notes
        self._now = now
        self._noted: dict[str, tuple[datetime, Work]] = {}

    def look(self) -> None:
        readings, now = self._readings(), self._now()
        for office in readings.offices:
            if office.id not in readings.checkouts:
                continue  # Git hat noch nicht geantwortet.
            work = work_in(office, readings.checkouts[office.id], readings.people)
            at, before = self._noted.get(office.id, (None, None))
            if at and work == before and now - at < AGAIN:
                continue
            with suppress(OSError):  # Die nächste Runde versucht es wieder.
                self._notes.note(office.id, work)
                self._noted[office.id] = now, work
