"""Was die Git-Ansicht zeigt: jeden Branch, wie er zum Hauptbranch steht, und den Verlauf."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from officorama.git.domain.drift import Lag
from officorama.git.domain.repository import Branch, Commit
from officorama.shared.language import SpokenError


class RepositoryError(SpokenError):
    """Git sagt gerade nicht, was es soll."""


class UnknownCommitError(RepositoryError):
    """Diesen Commit gibt es hier nicht, oder er ändert diese Datei nicht."""


class Outcome(StrEnum):
    """Was herauskäme, führte man den Branch jetzt mit dem Hauptbranch zusammen."""

    CLEAN = "glatt"
    CONFLICT = "konflikt"
    UNRELATED = "unverwandt"
    """Beide haben keinen gemeinsamen Anfang, etwa `gh-pages`. Den führt niemand zusammen."""
    UNKNOWN = "unbekannt"
    """Git ist älter als 2.38 oder braucht zu lange."""


@dataclass(frozen=True, slots=True)
class Trial:
    outcome: Outcome
    conflicts: tuple[str, ...] = ()
    """Die Dateien, in denen es zusammenstößt, sortiert und vom Ordner des Repos aus gesehen."""


@dataclass(frozen=True, slots=True)
class BranchState:
    branch: Branch
    last: Commit
    ahead: int | None = None
    """So viele Commits fehlen dem Hauptbranch; `None`, wenn es keinen gibt oder Git es nicht
    sagt."""
    behind: int | None = None
    """So viele des Hauptbranches fehlen hier."""
    unpushed: int | None = None
    """So viele Commits hat keine Gegenstelle; `None`, wenn das Repo keine hat."""
    behind_remote: int | None = None
    """So viele hat derselbe Branch dort mehr; `None`, wenn es ihn dort nicht gibt."""
    trial: Trial | None = None
    """`None`, wenn nichts zusammenzuführen ist."""
    lag: Lag | None = None
    """Gegen den neuesten Stand des Hauptbranches, den dieser Rechner kennt. Alles andere hier gilt
    gegen den lokalen. `None`, wo niemand aufholen muss."""
    committed: datetime | None = None
    """Zu `last`, wie bei `Logged`."""


@dataclass(frozen=True, slots=True)
class Logged:
    """Ein Commit im Verlauf, auch eine Zusammenführung."""

    commit: Commit
    parents: tuple[str, ...] = ()
    committed: datetime | None = None
    """Wann er so entstand, wie er ist. `commit.at` bleibt beim Ändern (`--amend`, Rebase) das alte.
    `None`: genau so, wie er geschrieben wurde."""


@dataclass(frozen=True, slots=True)
class Overview:
    main: BranchState | None
    """Der Hauptbranch; `None`, wenn es weder `main` noch `master` gibt."""
    branches: tuple[BranchState, ...] = ()
    """Alle anderen, dazu jeder Worktree, in dem keiner ausgecheckt ist."""
    log: tuple[Logged, ...] = ()
    """Das Neueste zuerst."""
    more: bool = False
    """Davor gibt es noch Commits."""


@dataclass(frozen=True, slots=True)
class ChangedFile:
    path: str
    added: int | None
    """Zeilen; beide `None`, wenn es kein Text ist."""
    removed: int | None


@dataclass(frozen=True, slots=True)
class CommitContent:
    logged: Logged
    text: str
    """Die ganze Nachricht."""
    files: tuple[ChangedFile, ...] = ()
    """Bei einer Zusammenführung, was sie in ihren Branch brachte."""


@dataclass(frozen=True, slots=True)
class FileChange:
    """Was ein Commit an einer Datei ändert, wie `git diff` es schreibt."""

    text: str
    cut: bool = False
    """Es ist nur der Anfang."""
