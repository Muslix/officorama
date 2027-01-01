"""Was das Büro sich merkt, damit nach einem Neustart jeder noch derselbe ist."""

from typing import Protocol

from officorama.buero.domain.acquaintance import Acquaintance
from officorama.buero.domain.readings import Places


class Memory(Protocol):
    def load(self) -> tuple[Acquaintance, ...]:
        """Wirft `OSError`, wenn es gerade nicht geht."""
        ...

    def save(self, people: tuple[Acquaintance, ...]) -> None:
        """Ganz oder gar nicht. Wirft `OSError`, wenn es nicht geht."""
        ...


class PlaceMemory(Protocol):
    """Welcher Rolle welcher Platz gehört, auch von Rollen, die es gerade nicht gibt."""

    def load(self) -> Places:
        """Wirft `OSError`, wenn es gerade nicht geht."""
        ...

    def save(self, places: Places) -> None:
        """Ganz oder gar nicht. Wirft `OSError`, wenn es nicht geht."""
        ...
