"""Was Git über ein Projekt weiß: seine Worktrees und die Commits seit gestern."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class Commit:
    """Ein gewöhnlicher Commit. Zusammenführungen zählen nicht, darin steckt keine neue Arbeit."""

    id: str
    at: datetime
    """Wann er geschrieben wurde, auch wenn er seitdem in einen anderen Branch umgezogen ist."""
    title: str
    docs: tuple[str, ...] = ()
    """Geänderte Dateien unter `docs`, von dort aus gesehen: `grafik/moewen.md`."""
    worktree: str | None = None
    """In diesem Worktree ist er entstanden; `None` im Hauptordner und wo es niemand mehr weiß."""


@dataclass(frozen=True, slots=True)
class Worktree:
    folder: str
    main: bool = False
    """Der Hauptordner des Projekts, in dem oft mehrere arbeiten."""
    changed: int = 0
    """So viele Dateien sind nicht committet, neue eingeschlossen."""
    docs: tuple[str, ...] = ()
    """Die davon unter `docs`."""
    unpushed: int = 0
    """So viele Commits hat keine Gegenstelle. Was auch im Hauptordner liegt, zählt nur dort."""

    @property
    def name(self) -> str:
        return self.folder.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


@dataclass(frozen=True, slots=True)
class Strand:
    """Woran gerade jemand arbeitet und was noch nicht im Hauptbranch ist: ein Branch, ein Worktree
    oder ein Branch in seinem Worktree.
    """

    branch: str | None = None
    """`None`, wenn dort der Hauptbranch oder gar keiner liegt."""
    worktree: str | None = None
    """Sein Ordner; `None`, wenn der Branch in keinem liegt."""


@dataclass(frozen=True, slots=True)
class Overlap:
    """Zwei, deren Zusammenführen schwierig wird oder werden kann. In `conflicts` oder `uncommitted`
    steht etwas, sortiert und vom Ordner des Projekts aus gesehen.
    """

    one: Strand
    other: Strand
    conflicts: tuple[str, ...] = ()
    """Hier stoßen ihre Commits zusammen."""
    uncommitted: tuple[str, ...] = ()
    """Beide ändern sie, mindestens einer hat das noch nicht committet. Ob es zusammenstößt, weiß
    Git noch nicht."""
    tried: bool = True
    """Git hat die Commits zur Probe zusammengeführt. Sonst sind `conflicts` die Dateien, die beide
    geändert haben."""


@dataclass(frozen=True, slots=True)
class Touched:
    """Was an einem Branch oder Worktree anders ist als im Hauptbranch, vom Ordner des Projekts aus
    gesehen. Umbenanntes steht mit altem und neuem Namen da, ein ganz neuer Ordner manchmal nur mit
    seinem Namen und `/`."""

    strand: Strand
    committed: frozenset[str] = frozenset()
    """Committet, aber noch nicht im Hauptbranch."""
    uncommitted: frozenset[str] = frozenset()


class Taken(StrEnum):
    """Wie ein Branch im Hauptbranch angekommen ist."""

    MERGED = "ganz"
    """Jeder seiner Commits ist dort, wie bei `git branch --merged`."""
    BY_CONTENT = "inhaltlich"
    """Die Commits sind andere, die Änderungen aber alle da, etwa nach einem Squash."""


@dataclass(frozen=True, slots=True)
class Branch:
    """Ein Branch dieses Rechners außer dem Hauptbranch."""

    name: str | None
    """`None`: ein Worktree, in dem keiner ausgecheckt ist."""
    tip: str
    """Sein letzter Commit."""
    worktree: str | None = None
    """Der Ordner, in dem er ausgecheckt ist."""
    lost: bool = False
    """Diesen Ordner gibt es nicht mehr, Git führt ihn aber noch."""
    taken: Taken | None = None
    """`None`, wenn im Hauptbranch noch etwas fehlt oder es keinen gibt."""


@dataclass(frozen=True, slots=True)
class Repository:
    asked: datetime
    """Als die Frage gestellt wurde. Was danach geschah, steht hier nicht sicher."""
    worktrees: tuple[Worktree, ...] = ()
    commits: tuple[Commit, ...] = ()
    """Aus allen Branches dieses Rechners. Wie Git sie ordnet: Vorn steht, was zuletzt in einen
    Branch kam, auch wenn es früher geschrieben wurde.
    """
    overlaps: tuple[Overlap, ...] = ()
    touched: tuple[Touched, ...] = ()
    """Nur, wo etwas anders ist."""
    branches: tuple[Branch, ...] = ()
    sign: str = ""
    """Ändert sich, sobald sich ein Branch, eine Gegenstelle oder ein Worktree bewegt."""
