"""Woher die Texte kommen: aus dem Ordner `docs` eines Projekts oder einem Test."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Page:
    text: str
    changed: datetime
    """Wann die Datei zuletzt geändert wurde."""


class UnreadableError(Exception):
    """Die Datei ist da, lässt sich aber gerade nicht lesen."""


class Project(Protocol):
    def page(self, name: str) -> Page | None:
        """Eine Datei unterhalb von `docs`; `None`, wenn es sie nicht gibt.

        Hat sie sich nicht geändert, kommt dieselbe `Page` wie beim letzten Mal zurück, ohne dass
        die Datei geöffnet wird. Wirft `UnreadableError`, wenn sie sich nicht lesen lässt.
        """
        ...
