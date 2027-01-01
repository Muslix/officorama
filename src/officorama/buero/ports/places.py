"""Wo die Rollen eines Büros sitzen."""

from collections.abc import Collection, Iterable, Mapping
from typing import Protocol

from officorama.buero.domain.readings import Desk, Places


class Floor(Protocol):
    def places(self) -> Places:
        """Was gerade gilt, nur Rollen, die es in ihrem Büro gibt."""
        ...

    def rendered(self) -> Collection[str]:
        """Büros, in denen jemand gerendert hat, seit das Programm läuft."""
        ...

    def places_for(self, office: str, roles: Iterable[str]) -> Mapping[str, Desk]:
        """Was gälte, wenn das Büro diese Rollen hätte. Ändert nichts."""
        ...
