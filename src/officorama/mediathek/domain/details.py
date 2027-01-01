"""Was die Liste nicht nennt, weil man dafür in die Datei oder ins Git sehen muss."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.credits import Credit
from officorama.mediathek.domain.order import Group


@dataclass(frozen=True, slots=True)
class Measure:
    """Leer, wo die Datei es nicht verrät, etwa weil sie beschädigt ist."""

    width: int | None = None
    height: int | None = None
    seconds: float | None = None


@dataclass(frozen=True, slots=True)
class Made:
    """Der letzte Commit, der eine der Dateien ändert."""

    commit: str
    at: datetime
    title: str
    docs: tuple[str, ...] = ()
    """Was er unter `docs` ändert, wie bei `git.domain.repository.Commit`."""


@dataclass(frozen=True, slots=True)
class Details:
    entry: Entry
    group: Group
    measures: Mapping[str, Measure]
    """Je Kennung einer Datei. Eine, die inzwischen weg ist, fehlt."""
    made: Made | None = None
    """`None` ohne Git, und solange noch nichts davon committet ist."""
    uncommitted: bool = False
    """Eine der Dateien ist seitdem geändert oder ganz neu."""
    credit: Credit | None = None
