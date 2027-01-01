"""Woher frühere Fassungen kommen: aus dem Git eines Projekts."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from officorama.mediathek.domain.media import File, Opened
from officorama.mediathek.domain.refusals import GoneError
from officorama.mediathek.domain.versions import Past


class Versions(Protocol):
    """Aus jedem Thread. Checkt nie etwas aus."""

    def past(self, anchor: File, files: Sequence[File]) -> Past:
        """Was sich an `files` änderte. `anchor` ist eine davon und zieht die anderen mit, wenn sie
        umbenannt wird. Leer ohne Git. Wirft `UnreadableError`."""
        ...

    def beside(self, commit: str, folder: str) -> tuple[File, ...]:
        """Was damals direkt in diesem Ordner lag. Ohne Zeit, denn Git kennt keine. Wirft
        `GoneError`."""
        ...

    def texts(self, commit: str, files: Sequence[File]) -> Mapping[str, bytes]:
        """Je Pfad der Inhalt kleiner Dateien aus `beside`, alle auf einmal. Wirft `GoneError`."""
        ...

    def open(self, commit: str, path: str) -> Opened:
        """Wirft `GoneError`, auch, wenn sie zu groß ist."""
        ...


class NoVersions(Versions):
    """Für ein Projekt, zu dem niemand frühere Fassungen kennt."""

    def past(self, anchor: File, files: Sequence[File]) -> Past:
        return Past()

    def beside(self, commit: str, folder: str) -> tuple[File, ...]:
        return ()

    def texts(self, commit: str, files: Sequence[File]) -> Mapping[str, bytes]:
        return {}

    def open(self, commit: str, path: str) -> Opened:
        raise GoneError
