"""Der Explorer von Windows."""

from pathlib import Path
from typing import Protocol


class Explorer(Protocol):
    def show(self, file: Path) -> None:
        """Öffnet den Ordner und markiert die Datei darin. Geöffnet wird sie nicht.

        Wirft `OSError`, wenn es nicht geht.
        """
        ...
