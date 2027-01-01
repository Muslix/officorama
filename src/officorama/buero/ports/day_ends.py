"""Tagesabschlüsse zum Nachlesen."""

from typing import Protocol

from officorama.buero.domain.day_end import DayEnds


class DayEndMemory(Protocol):
    def load(self) -> DayEnds:
        """Wirft `OSError`, wenn es gerade nicht geht."""
        ...

    def save(self, ends: DayEnds) -> None:
        """Ganz oder gar nicht. Wirft `OSError`, wenn es nicht geht."""
        ...
