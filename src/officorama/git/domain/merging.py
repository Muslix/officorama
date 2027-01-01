"""Einen Branch in den Hauptbranch zusammenführen (docs/adr/0063-das-buero-fuehrt-zusammen.md)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from officorama.shared.language import Sentence, SpokenError

TRIES = 3
"""So oft beginnt es höchstens, wenn der Hauptbranch sich inzwischen bewegt hat."""


class Stage(StrEnum):
    """Die deutschen Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    FETCHING = "holt"
    JOINING = "fuehrt_zusammen"
    CHECKING = "prueft"
    CHECKING_MAIN = "prueft_haupt"
    """Der Prüfbefehl war rot. Jetzt läuft er ohne den Branch: War er es vorher schon?"""
    PUSHING = "pusht"
    """Ab hier lässt es sich nicht mehr abbrechen."""


class Failure(StrEnum):
    """Warum nichts zusammengeführt ist. Auch diese Werte stehen in der Schnittstelle."""

    OBSTACLE = "hindernis"
    """Eine Voraussetzung fehlt."""
    CONFLICT = "konflikt"
    RED = "rot"
    SLOW = "zeitlimit"
    """Der Prüfbefehl brauchte zu lange."""
    MAIN_RED = "hauptbranch_rot"
    """Der Prüfbefehl ist es auch ohne den Branch."""
    MOVED = "bewegt"
    """Bei jedem Versuch kam etwas dazu."""
    REFUSED = "abgelehnt"
    PROTECTED = "geschuetzt"
    """Der Dienst verlangt einen Pull Request."""
    CANCELLED = "abgebrochen"
    TROUBLE = "stoerung"


class MergeError(SpokenError):
    def __init__(
        self,
        failure: Failure,
        why: Sentence,
        files: Sequence[str] = (),
        output: str = "",
        commits: Sequence[str] = (),
    ) -> None:
        super().__init__(why)
        self.failure = failure
        self.files = tuple(files)
        """Bei einem Konflikt, wo es zusammenstößt."""
        self.output = output
        """Was der Prüfbefehl oder die Gegenstelle dazu sagte."""
        self.commits = tuple(commits)
        """Bei einem Konflikt, was der Hauptbranch an diesen Dateien inzwischen änderte."""


@dataclass(frozen=True, slots=True)
class Wanted:
    branch: str
    tip: str | None
    """Dieser Commit ist geprüft. Ist der Branch inzwischen weiter, wird nichts daraus. `None`:
    der, an dem er jetzt endet."""
    message: str
    """Die Nachricht des Commits, der dabei entsteht."""
    ticket: str
    """Wofür es geschieht. Steht nach einem Absturz noch da, siehe `Landing`."""
    check: str | None = None
    """Der Prüfbefehl; `None`: ohne."""
    limit: float = 600
    """So viele Sekunden darf er dauern."""
    approved: datetime | None = None
    """Wann er geprüft wurde. Kam seither mehr dazu als der Hauptbranch, wird nichts daraus."""
    blames: bool = False
    """Ob ein roter Prüfbefehl auch ohne den Branch laufen soll: Es geht darum, wer schuld ist."""


@dataclass(frozen=True, slots=True)
class Local:
    """Wie es im Repo auf diesem Rechner steht."""

    main: str
    """Wie der Hauptbranch heißt."""
    tip: str
    changed: int
    """Was im Worktree des Branches nicht committet ist."""
    midway: bool
    """Dort läuft gerade ein Rebase oder Merge."""
    approved: str | None = None
    """Wo er stand, als er geprüft wurde; `None`, wenn Git es nicht mehr weiß."""


@dataclass(frozen=True, slots=True)
class There:
    """Wo die beiden Branches bei `origin` enden; `None`, wenn es sie dort nicht gibt."""

    main: str | None
    branch: str | None


@dataclass(frozen=True, slots=True)
class Landing:
    """Was bei `origin` angekommen ist oder gerade dorthin unterwegs."""

    ticket: str
    branch: str
    commit: str
    main: str


@dataclass(frozen=True, slots=True)
class Merged:
    landing: Landing
    already: bool
    """Er war es schon, das Büro hat nichts gepusht."""
    behind: Sentence | None
    """Warum der Hauptordner nicht nachgezogen ist; `None`, wenn er auf dem neuen Stand ist."""
    output: str = ""
    """Was der Prüfbefehl sagte."""
