"""Terminals im Hintergrund: Sitzungen, deren Fenster das Büro geöffnet und versteckt hat (Spec 8).

Keine davon darf unbemerkt laufen. Darum zählt nicht nur, wer in der Sitzungsliste steht, sondern
jedes Fenster: Wer sich nicht meldet, wartet dort vielleicht auf den Nutzer.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class Launched:
    """Ein Start im Hintergrund, so wie er auf der Platte steht. Er überlebt das Büro."""

    id: str
    """Die Kennung seines Briefkastens."""
    session: str
    """Mit diesem Gespräch begann es. Nach `/clear` läuft dort ein anderes."""
    begun: datetime
    window: int | None = None
    """Das Fenster der Konsole; `None`, solange sich das Startskript nicht gemeldet hat."""
    held: bool = False
    """Das Startskript läuft noch, also gibt es auch das Fenster noch."""
    failed: bool = False
    """`claude` endete mit einem Fehler. Der steht im Fenster, bis der Nutzer es schließt."""
    clears: bool = False
    """Das Startskript kann den Kontext seiner Sitzung leeren."""
    leaves: bool = False
    """Es kann sie auch beenden."""


class Trouble(StrEnum):
    """Warum der Nutzer in das Terminal sehen soll, obwohl dort keine Sitzung zu erkennen ist."""

    SILENT = "stumm"
    """Etwa an der Frage, ob Claude dem Ordner trauen darf, oder an der Anmeldung."""
    FAILED = "fehler"
    MISSING = "fehlt"
    """Das Startskript kam nie in Gang. Es gibt kein Fenster zu zeigen."""


@dataclass(frozen=True, slots=True)
class Terminal:
    id: str
    visible: bool | None
    """`None`, wenn es kein Fenster gibt."""
    since: datetime
    """Seit wann sie sich nicht meldet, sonst der Start."""
    trouble: Trouble | None = None
    clears: bool = False
    """Darin kann das Büro die Sitzung mit leerem Kontext weitermachen lassen."""
    leaves: bool = False
    """Daraus kann das Büro die Sitzung nach Hause schicken."""
    marked: str | None = None
    """Welche Markierung darin die Sitzung anhält; `None`, solange nichts markiert ist."""

    @property
    def is_lost(self) -> bool:
        """Hier läuft keine Sitzung, und es kommt auch keine mehr. Ihre Rolle ist wieder frei."""
        return self.trouble in {Trouble.FAILED, Trouble.MISSING}


@dataclass(frozen=True, slots=True)
class Terminals:
    present: Mapping[int, Terminal] = field(default_factory=dict[int, Terminal])
    """Je Prozess einer laufenden Sitzung ihr Terminal."""
    calling: Mapping[str, Terminal] = field(default_factory=dict[str, Terminal])
    """Je Kennung, mit der es begann, ein Terminal, in das der Nutzer sehen soll."""

    def ids(self) -> set[str]:
        return {each.id for each in (*self.present.values(), *self.calling.values())}
