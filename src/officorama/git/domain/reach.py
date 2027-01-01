"""Ob ein Commit schon im Hauptbranch ist (docs/adr/0075-abgegebener-stand.md)."""

from dataclasses import dataclass
from enum import StrEnum


class Reach(StrEnum):
    """Die Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5) und am Board."""

    WAITING = "offen"
    CLASHING = "konflikt"
    """Noch nicht dort, und so, wie sein Branch ist, ließe er sich nicht zusammenführen."""
    THERE = "im_hauptbranch"
    NEVER = "kommt_nicht"
    """Niemand führt ihn mehr zusammen, etwa weil es seinen Branch nicht mehr gibt."""
    UNKNOWN = "unbekannt"
    """Git antwortet nicht."""


@dataclass(frozen=True, slots=True)
class Whereabouts:
    reach: Reach = Reach.WAITING
    files: tuple[str, ...] = ()
    """Woran es bei `CLASHING` liegt, sortiert und vom Ordner des Projekts aus gesehen."""

    @property
    def holds_up(self) -> bool:
        """Ob andere noch darauf warten."""
        return self.reach in (Reach.WAITING, Reach.CLASHING)

    @property
    def is_final(self) -> bool:
        """Danach muss niemand mehr nachsehen."""
        return self.reach in (Reach.THERE, Reach.NEVER)


@dataclass(frozen=True, slots=True)
class Tip:
    """Was jemand gebaut hat: der letzte Commit davon und der Branch, auf dem er entstand."""

    commit: str
    branch: str = ""
    """Leer, wenn keiner ausgecheckt war."""
