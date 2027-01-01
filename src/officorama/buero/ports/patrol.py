"""Die Wachrunde: was über einen Neustart gilt."""

from typing import Protocol

from officorama.buero.domain.patrol import Patrol


class PatrolMemory(Protocol):
    def load(self) -> Patrol:
        """Wirft `OSError`, wenn es sich nicht lesen lässt: Dann stupst das Büro niemanden an."""
        ...

    def save(self, patrol: Patrol) -> None: ...
