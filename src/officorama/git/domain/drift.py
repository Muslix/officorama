"""Wie weit ein Branch vom neuesten Stand des Hauptbranches weg ist, und was dort neu ist, das ihn
angeht (docs/adr/0066)."""

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Newest:
    """Der neueste Stand des Hauptbranches, den dieser Rechner kennt."""

    name: str
    """`origin/main`, wenn der lokale nur hinterherhinkt, sonst `main`. So holt man ihn herein."""
    commit: str


@dataclass(frozen=True, slots=True)
class Lag:
    behind: int = 0
    """So viele Commits des Hauptbranches fehlen hier."""
    conflicts: tuple[str, ...] = ()
    """Wo beide zusammenstoßen, sortiert und vom Ordner des Projekts aus gesehen."""
    taken: bool = False
    """Alles von ihm ist dort schon angekommen."""
    unrelated: bool = False
    """Beide haben keinen gemeinsamen Anfang: Git holt den einen nicht in den anderen."""

    @property
    def can_be_asked(self) -> bool:
        """Ob es lohnt, jemanden eigens um das Aufholen zu bitten."""
        return self.behind > 0 and not self.taken and not self.unrelated


@dataclass(frozen=True, slots=True)
class Drift:
    main: Newest
    lags: Mapping[str, Lag] = field(default_factory=dict[str, Lag])
    """Je Branch, nach dem gefragt war und den es gibt."""


@dataclass(frozen=True, slots=True)
class Arrival:
    """Ein Commit, der im Hauptbranch neu ist und Dateien ändert, an denen der Branch auch ist."""

    commit: str
    title: str
    files: tuple[str, ...]
    """Nur die gemeinsamen, sortiert und vom Ordner des Projekts aus gesehen."""
