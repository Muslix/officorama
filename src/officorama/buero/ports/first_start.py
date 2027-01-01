"""Was die Seite beim allerersten Start wissen muss (docs/spec.md, Abschnitt 12)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from officorama.shared.language import Language
from officorama.steuerung.domain.readiness import Readiness


class System(StrEnum):
    WINDOWS = "windows"
    LINUX = "linux"


@dataclass(frozen=True, slots=True)
class Surroundings:
    """Wo das Büro läuft."""

    system: System
    reads: str
    """Der Ordner von Claude Code."""
    keeps: str
    """Der eigene Datenordner."""


class FirstStart(Protocol):
    @property
    def surroundings(self) -> Surroundings: ...

    def never_opened(self) -> bool:
        """Ob hier noch nie ein Büro eröffnet war. Wer alle wieder schloss, kennt sich aus. Wirft
        `SourceError`, wenn das gerade niemand weiß."""
        ...

    def claude(self) -> Readiness: ...


class Demonstration(Protocol):
    """Die Vorführung neben dem echten Büro."""

    def open(self, language: Language, /) -> str:
        """Ihre Adresse. Läuft sie schon, ist es dieselbe. Wirft `StageError`."""
        ...

    def close(self) -> None:
        """Beendet sie, falls sie läuft."""
        ...
