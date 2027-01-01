"""Woher wir wissen, was die Helfer einer Sitzung tun."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.sitzungen.domain.helper import About, HelperEntry


@dataclass(frozen=True, slots=True)
class HelperPage:
    """Neues aus dem Protokoll eines Helfers."""

    file: str
    helper: str
    session: str
    about: About
    entries: tuple[HelperEntry, ...]
    afresh: bool
    """Alles, was wir über ihn wussten, gilt nicht mehr: Es ist der Einstieg."""


@dataclass(frozen=True, slots=True)
class HelperRound:
    files: frozenset[str] = frozenset()
    """Alle, um die es gerade geht."""
    pages: tuple[HelperPage, ...] = ()
    unreadable: bool = False
    """Mindestens eine Datei ließ sich nicht lesen."""


class HelperFiles(Protocol):
    def read(self, folders: Mapping[str, str], now: datetime) -> HelperRound:
        """Was seit dem letzten Aufruf dazukam, von allen Helfern, die heute schrieben. `folders`
        sagt zu jeder Sitzung, wo sie arbeitet."""
        ...
