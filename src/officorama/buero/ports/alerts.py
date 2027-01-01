"""Warnungen: was über einen Neustart gilt."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


class UnknownAlertError(Exception):
    """Diese Warnung gilt nicht (mehr)."""


class Acknowledgements(Protocol):
    def acknowledge(self, alert: str) -> None:
        """Der Nutzer hat sie verstanden, dieselbe kommt nicht wieder. Noch einmal schadet nicht.

        Darf aus jedem Thread kommen. Wirft `UnknownAlertError` und `OSError`, wenn es sich nicht
        speichern lässt.
        """
        ...


@dataclass(frozen=True, slots=True)
class Overload:
    """Der PC ist fast voll. Wann das begann, steht in keinem Protokoll."""

    since: datetime
    until: datetime
    """Wann es zuletzt noch so war."""


@dataclass(frozen=True, slots=True)
class Pair:
    """Zwei, die dieselben Dateien ändern. Erst eine weitere Datei ist ein neuer Anlass."""

    office: str
    files: frozenset[str]
    since: datetime
    """Seit wann es diese Dateien sind."""


@dataclass(frozen=True, slots=True)
class Remembered:
    understood: Mapping[str, datetime]
    """Welche Warnungen der Nutzer verstanden hat und seit wann."""
    overload: Overload | None = None
    """Die letzte, vor der das Büro warnte."""
    pairs: Mapping[str, Pair] = field(default_factory=dict[str, Pair])
    """Je Kennung eines Paars."""


class AlertMemory(Protocol):
    def load(self) -> Remembered: ...

    def save(self, remembered: Remembered) -> None: ...
