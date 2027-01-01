"""Woher die Einträge kommen: aus den Protokollen von Claude Code oder einem Test."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from officorama.sitzungen.domain.events import Entry
from officorama.sitzungen.domain.session import Session


class Beginning(StrEnum):
    """Wie sich die gelesenen Zeilen an die der vorigen Runde anschließen."""

    CONTINUED = "weiter"
    FIRST = "zum ersten Mal"  # kein Text: Wert im Programm, wie alle hier.
    """Das meiste davon ist Vergangenheit, bei großen Dateien fehlt der Anfang."""
    AGAIN = "von vorn"  # kein Text: ebenso.
    """Die Datei ist kürzer oder eine andere: Manches davon kam schon einmal."""
    OPENING = "der Anfang"  # kein Text: ebenso.
    """Die ersten Zeilen einer Datei, die wir sonst nur vom Ende her lesen. Sie sagen nur, wie das
    Gespräch begann, und kommen nach den anderen."""
    LAST = "das Ende"  # kein Text: ebenso.
    """Die letzten Zeilen eines Helfers, der beim Einstieg schon lange schwieg. Sie sagen nur, wann
    er zuletzt schrieb: Was darin offen ist, läuft nicht mehr."""


@dataclass(frozen=True, slots=True)
class Page:
    """Neue Zeilen aus einer Datei: dem Protokoll der Sitzung oder dem eines ihrer Helfer."""

    helper: str | None
    """Wessen Datei es ist; `None` für das Protokoll der Sitzung selbst."""
    beginning: Beginning
    rows: Sequence[Sequence[Entry] | None]
    """Je Zeile ihre Einträge; `None`, wenn wir sie nicht verstehen."""


class UnreadableError(Exception):
    """Die Datei ist da, lässt sich aber gerade nicht lesen."""


class Transcripts(Protocol):
    def news(self, session: Session, now: datetime) -> Iterable[Page]:
        """Was seit dem letzten Aufruf dazukam. Wirft `UnreadableError`, wenn es nicht geht."""
        ...
