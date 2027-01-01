"""Eine laufende Claude-Sitzung, wie Claude Code sie selbst verzeichnet."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

_FILETIME_BEGINS = datetime(1601, 1, 1, tzinfo=UTC)


class Status(StrEnum):
    """Was Claude Code selbst über die Sitzung sagt (docs/spec.md, 3.1)."""

    BUSY = "busy"
    IDLE = "idle"
    WAITING = "waiting"
    """Im Terminal wartet etwas auf den Nutzer: eine Frage, eine Freigabe, ein Dialog."""
    SHELL = "shell"
    """Ein Befehl läuft noch."""


@dataclass(frozen=True, slots=True)
class Session:
    id: str
    pid: int
    started: int | None
    """Startzeit des Prozesses als FILETIME, damit eine neu vergebene Nummer auffällt."""
    name: str
    folder: str
    status: Status | None
    """`None`, wenn der Eintrag keinen nennt. Dann bleibt nur, was im Protokoll steht."""
    address: str | None
    """Adresse, unter der andere Sitzungen schreiben: So wird aus dem Empfänger ein Name."""
    updated_ms: int
    waiting_for: str = ""
    """Worauf sie wartet, in den Worten von Claude Code."""
    version: str | None = None
    """Die von Claude Code; `None`, wenn der Eintrag keine nennt."""
    gaps: tuple[str, ...] = ()
    """Felder, die sonst jeder Eintrag hat und dieser nicht oder anders."""
    strange_status: str = ""
    """Ein Zustand, den wir nicht kennen. In `status` steht dann `busy`."""

    @property
    def began(self) -> datetime | None:
        """Seit wann ihr Prozess läuft."""
        return None if self.started is None else moment_of(self.started)

    @property
    def updated(self) -> datetime:
        return datetime.fromtimestamp(self.updated_ms / 1000, UTC)

    @property
    def unnamed(self) -> bool:
        """Niemand hat ihr einen Namen gegeben, wir zeigen den Anfang der Kennung."""
        return self.name == name_without(self.id)


def name_without(identifier: str) -> str:
    """So heißt eine Sitzung ohne Namen."""
    return identifier[:8]


def moment_of(filetime: int) -> datetime:
    """FILETIME zählt in Schritten von 100 ns ab 1601."""
    return _FILETIME_BEGINS + timedelta(microseconds=filetime // 10)
