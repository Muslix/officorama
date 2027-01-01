"""Damit eine Uhr im Test erst weitergeht, wenn das Büro die vorige Zeit gesehen hat."""

import time
from collections.abc import Callable

import pytest

from officorama.buero.adapters.demo import Day
from officorama.buero.application.day_ending import DayEnding

LONGEST = 10.0
"""So viele Sekunden darf eine Runde auf einem überlasteten Rechner dauern."""


class Rounds:
    """Merkt sich, wann die Vorführung zuletzt gelesen wurde und wann das Büro nach dem Feierabend
    sah. So hängt der Test nicht davon ab, wie schnell der Rechner gerade ist."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.read = self.looked = 0.0
        """Wann das Jüngste begann, das schon fertig ist."""
        people, tend = Day.people, DayEnding.tend

        def reading(day: Day, elapsed: float) -> object:
            begun = time.monotonic()
            found = people(day, elapsed)
            self.read = max(self.read, begun)
            return found

        def looking(ending: DayEnding) -> None:
            begun = time.monotonic()
            tend(ending)
            self.looked = max(self.looked, begun)

        monkeypatch.setattr(Day, "people", reading)
        monkeypatch.setattr(DayEnding, "tend", looking)
        monkeypatch.setattr("officorama.buero.adapters.demo._DemoSource.interval", 0.02)

    def settle(self, *, evening: bool) -> None:
        """Wartet, bis neu gelesen ist und das Büro danach einmal nachsah. Das tut es nur, solange
        irgendwo Feierabend ist."""
        self._wait(lambda: self.read)
        if evening:
            self._wait(lambda: self.looked)

    def _wait(self, latest: Callable[[], float]) -> None:
        now = time.monotonic()
        while latest() <= now:
            assert time.monotonic() < now + LONGEST, "Das Büro liest nicht mehr nach."
            time.sleep(0.005)
