"""Vorschaubilder und Maße."""

from collections.abc import Callable
from typing import BinaryIO, Protocol

from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.media import File, Kind
from officorama.mediathek.domain.sprites import Still


class Previews(Protocol):
    """Jedes ist ein WebP."""

    def kept(self, place: str, file: File) -> bytes | None:
        """Aus dem Zwischenspeicher. `place` ist der Ordner des Projekts."""
        ...

    def make(self, place: str, file: File, data: BinaryIO) -> bytes:
        """Braucht bei einem großen Bild eine Sekunde und viel Speicher, also immer nur eines auf
        einmal. Wirft `NoPreviewError`."""
        ...

    def compose(
        self, place: str, file: File, still: Still, open_file: Callable[[File], BinaryIO]
    ) -> bytes:
        """Wie `make`, aus den Ausschnitten eines Sprites. `file` steht für alles, woraus es
        entsteht: Ändert sich davon etwas, muss sich auch `file` ändern."""
        ...


class Measuring(Protocol):
    def __call__(self, data: BinaryIO, kind: Kind) -> Measure:
        """Wirft nie."""
        ...
