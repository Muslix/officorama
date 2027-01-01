"""Plätze für schwere Programme, wie das Büro sie vergibt (docs/adr/0092-plaetze.md)."""

from datetime import datetime
from typing import Protocol

from officorama.plaetze.domain.line import Line, Request, Scene


class Slots(Protocol):
    def lines(self) -> tuple[Line, ...]:
        """Was zuletzt galt. Darf aus jedem Thread kommen."""
        ...

    def tend(self, scene: Scene, now: datetime) -> tuple[Request, ...]:
        """Eine Runde. Liefert, wer dran ist und es noch nicht weiß. Wirft `LineError`."""
        ...

    def told(self, request: Request) -> None:
        """Jetzt weiß sie es. Wirft `LineError`."""
        ...
