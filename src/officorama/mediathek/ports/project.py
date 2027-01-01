"""Woher die Dateien kommen: aus dem Ordner eines Projekts."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from officorama.mediathek.domain.details import Made
from officorama.mediathek.domain.media import File, Opened
from officorama.mediathek.domain.order import Order


@dataclass(frozen=True, slots=True)
class Found:
    files: tuple[File, ...] = ()
    descriptions: tuple[File, ...] = ()
    """JSON-Dateien, die Sprites beschreiben."""
    credits: tuple[File, ...] = ()
    """Jede `CREDITS.md`."""
    complete: bool = True
    missing: tuple[str, ...] = ()
    """Dazugenommene Ordner, die gerade nicht da sind."""
    folders: tuple[tuple[str, int], ...] = ()
    """Je Ordner mit Medien und je Ordner darüber, wann sich darin zuletzt etwas änderte.
    Eine Zeit, die nie stimmt, heißt: beim nächsten Mal noch einmal lesen."""


@dataclass(frozen=True, slots=True)
class Written:
    """Was das Projekt über seine Medien schreibt."""

    texts: tuple[File, ...] = ()
    """Code, Szenen, Daten und Beschreibungen, ohne `CREDITS.md`."""
    media: tuple[str, ...] = ()
    """Jedes Medium im Projekt, auch aus ausgeblendeten Gruppen."""
    complete: bool = True


@dataclass(frozen=True, slots=True)
class Spot:
    """Wohin ein geschriebener Pfad führt."""

    path: str
    """Wie `File.path`."""
    file: File | None
    """`None`, wenn dort keine Datei liegt oder eine Verknüpfung nach draußen."""


type Find = Callable[[str], Spot | None]
"""`None`, wenn der Pfad nicht in das Projekt oder einen dazugenommenen Ordner führt. Auf der Platte
sieht es dann gar nicht erst nach."""


class Project(Protocol):
    def find(self, order: Order) -> Found:
        """Liest alles. Wirft `UnreadableError`, siehe `domain/refusals.py`."""
        ...

    def moving(self, files: Sequence[File], order: Order) -> frozenset[File]:
        """Welche dieser Bilder sich bewegen. Merkt es sich, bis sich eine Datei ändert."""
        ...

    def written(self, order: Order) -> Written:
        """Liest noch keinen Text. Wirft `UnreadableError`."""
        ...

    def at(self, path: str) -> File | None:
        """Was dort liegt, auch wenn Git es nicht kennt. `None`, wenn es das nicht gibt."""
        ...

    def finder(self, order: Order) -> Find:
        """Für eine einzige Frage: Ob ein Ordner da ist, sieht es dabei nur einmal nach."""
        ...

    def unchanged(self, found: Found, order: Order) -> bool:
        """Sieht nur nach, ob sich an diesen Dateien und Ordnern etwas geändert hat. `order` ist
        die, mit der sie gefunden wurden."""
        ...

    def open(self, file: File, order: Order) -> Opened:
        """Nur zum Lesen. Wirft `GoneError`."""
        ...

    def place(self, file: File, order: Order) -> Path:
        """Wo die Datei auf diesem Rechner liegt, geprüft wie bei `open`. Wirft `GoneError`."""
        ...

    def made(self, files: Sequence[File]) -> tuple[Made | None, bool]:
        """Der letzte Commit, und ob danach noch etwas geändert wurde."""
        ...

    def folder(self, text: str) -> str:
        """Ein Ordner so geschrieben wie `File.path`. Wirft `FolderRefusedError`."""
        ...
