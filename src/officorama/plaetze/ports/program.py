"""Was der Befehl startet."""

from collections.abc import Sequence
from typing import Protocol


class Started(Protocol):
    def wait(self, seconds: float) -> int | None:
        """Womit es endete; `None`, wenn es nach dieser Zeit noch läuft."""
        ...


class Programs(Protocol):
    def start(self, command: Sequence[str]) -> Started:
        """Wirft `OSError`, wenn es das nicht gibt."""
        ...
