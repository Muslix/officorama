"""Wo die Releases liegen."""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from officorama.fassung.domain.release import Release
from officorama.fassung.domain.version import Version


class Shelf(Protocol):
    def releases(self) -> Sequence[Release]:
        """Die letzten, in beliebiger Folge. Wirft `UpdateError`."""
        ...

    def fetch(self, version: Version, name: str, folder: Path) -> None:
        """Legt die Datei `name` dieses Releases in `folder`. Wirft `UpdateError`."""
        ...
