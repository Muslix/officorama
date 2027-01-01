"""Was beim Aktualisieren geschieht und was dabei schiefgehen kann."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from officorama.shared.language import Sentence, SpokenError


class Step(StrEnum):
    """In dieser Reihenfolge. Bis `SAVING` läuft das Büro, als wäre nichts."""

    LOADING = "laden"
    SETTING_UP = "einrichten"
    TRYING = "ausprobieren"
    SAVING = "sichern"
    SWITCHING = "umschalten"


class UpdateError(SpokenError):
    """Es geht nicht weiter, und geändert ist nichts. `why` ist ein ganzer Satz."""


class Outcome(StrEnum):
    """Warum das Umschalten nicht ging."""

    BUSY = "besetzt"
    START = "start"
    DATA = "daten"
    FULL = "platz"


@dataclass(frozen=True, slots=True)
class Report:
    """Wie das letzte Umschalten ausging, bis der Nutzer es gelesen hat."""

    before: str
    wanted: str
    back: bool
    problem: Outcome | None


@dataclass(frozen=True, slots=True)
class Loss:
    """Was beim Zurückgehen fehlte, denn die Fassung von damals könnte es nicht lesen."""

    file: str
    changes: int | None
    """Wie viele Änderungen es sind; `None`, wenn sie niemand zählt."""


@dataclass(frozen=True, slots=True)
class Previous:
    """Die Fassung von vorher, mit ihren Daten."""

    version: str
    saved: datetime


@dataclass(frozen=True, slots=True)
class Notes:
    """Was sich das Büro dazu merkt."""

    previous: Previous | None = None
    later: str | None = None
    """Diese Version will der Nutzer jetzt nicht."""
    report: Report | None = None


@dataclass(frozen=True, slots=True)
class Progress:
    """Woran es gerade arbeitet, oder woran es zuletzt scheiterte."""

    step: Step | None = None
    wanted: str | None = None
    trouble: str | Sentence | None = None
