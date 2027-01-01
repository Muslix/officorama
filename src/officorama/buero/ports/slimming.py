"""Woran das Büro sieht, was eine Sitzung laden würde und was davon gebraucht wird."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.buero.domain.spending import Former
from officorama.steuerung.domain.slim import Call, Stock


class Shelf(Protocol):
    def look(self, folder: str) -> Stock:
        """Was eine Sitzung in diesem Ordner laden würde. Wirft nie."""
        ...


@dataclass(frozen=True, slots=True)
class Calls:
    """Die Aufrufe der Sitzungen eines Büros."""

    since: datetime
    """Was davor war, zählt nicht mit."""
    sessions: Mapping[str, Mapping[Call, int]]
    """Je Kennung einer Sitzung, wie oft sie was aufrief."""


class Usage(Protocol):
    def calls(self, office: str) -> Calls | None:
        """`None`, wenn noch nichts gezählt ist."""
        ...

    def known(self) -> Mapping[str, Former]:
        """Je Kennung einer Sitzung, wem sie gehört oder gehörte."""
        ...


@dataclass(frozen=True, slots=True)
class Slimmer:
    shelf: Shelf
    usage: Usage
