"""Der Nutzer gibt einer Person eine Rolle."""

from collections.abc import Mapping
from datetime import date
from typing import Protocol


class UnknownPersonError(Exception):
    """Niemand mit dieser Kennung ist im Büro."""


class Roles(Protocol):
    def give_role(self, person: str, role: str | None) -> None:
        """`None`: Die Rolle ergibt sich wieder von selbst.

        Wirft `UnknownPersonError`, und `OSError`, wenn sich die Wahl nicht speichern lässt; dann
        gilt sie auch nicht.
        """
        ...

    def last_held(self) -> Mapping[str, Mapping[str, date]]:
        """Je Büro und Rolle der letzte Tag, an dem sie jemand hatte. Antwortet sofort."""
        ...
