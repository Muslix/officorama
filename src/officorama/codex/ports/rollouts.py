"""Woher die Einträge kommen: aus den Protokollen von Codex oder einem Test."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.codex.domain.entries import Entry


@dataclass(frozen=True, slots=True)
class Page:
    """Neue Zeilen aus dem Protokoll eines Auftrags."""

    file: str
    entries: Sequence[Entry]
    afresh: bool
    """Alles, was wir über ihn wussten, gilt nicht mehr: Es ist der Einstieg."""


@dataclass(frozen=True, slots=True)
class Round:
    files: frozenset[str] = frozenset()
    """Alle, um die es gerade geht."""
    pages: tuple[Page, ...] = ()
    unreadable: bool = False
    """Mindestens eine Datei ließ sich nicht lesen."""


class Rollouts(Protocol):
    def read(self, now: datetime) -> Round:
        """Was seit dem letzten Aufruf dazukam. Ohne Codex auf diesem PC ist das nichts."""
        ...
