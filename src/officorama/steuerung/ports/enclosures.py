"""Wo liegt, was der Nutzer an Nachrichten hängt."""

from collections.abc import Sequence
from typing import Protocol

from officorama.steuerung.domain.enclosures import Stored


class Enclosures(Protocol):
    def keep(self, name: str, data: bytes) -> None:
        """Wirft `OSError`, wenn es nicht geht; dann liegt nichts da."""
        ...

    def path(self, name: str) -> str:
        """Der volle Pfad, unter dem eine Sitzung ihn liest. Wirft `UnknownEnclosureError`."""
        ...

    def all(self) -> Sequence[Stored]: ...

    def remove(self, name: str) -> None:
        """So weit es gerade geht. Was noch offen ist, kommt beim Aufräumen dran."""
        ...
