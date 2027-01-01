"""Das Heft mit den letzten Fehlern. Es liegt im Speicher und endet mit dem Programm."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from threading import Lock

from officorama.diagnose.domain.trouble import Fault, Trouble
from officorama.shared.language import Sentence

KEPT = 30
"""So viele verschiedene Fehler behalten wir, die neuesten."""


class Notebook:
    """Aus jedem Thread."""

    def __init__(self, now: Callable[[], datetime]) -> None:
        self._now = now
        self._lock = Lock()
        self._troubles: dict[tuple[Sentence, Fault], Trouble] = {}
        """Der jüngste zuletzt."""

    def note(self, said: Sentence, fault: Fault) -> None:
        """Geschieht dasselbe noch einmal, zählt es nur weiter: Sonst verdrängt es alles andere."""
        key = said, fault
        with self._lock:
            known = self._troubles.pop(key, None)
            now = self._now()
            self._troubles[key] = (
                replace(known, last=now, count=known.count + 1)
                if known
                else Trouble(said, fault, now)
            )
            while len(self._troubles) > KEPT:
                del self._troubles[next(iter(self._troubles))]

    def troubles(self) -> tuple[Trouble, ...]:
        """Der jüngste zuerst."""
        with self._lock:
            return tuple(reversed(self._troubles.values()))
