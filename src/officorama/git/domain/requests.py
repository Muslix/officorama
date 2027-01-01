"""Offene Pull Requests und die Prüfungen am Hauptbranch (docs/spec.md, 3.16)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from officorama.shared.language import Sentence


class CheckState(StrEnum):
    RUNNING = "laeuft"
    GREEN = "gruen"
    RED = "rot"
    CANCELLED = "abgebrochen"
    """Niemand weiß, wie es ausgegangen wäre. Das ist kein Fehler."""


@dataclass(frozen=True, slots=True)
class Checks:
    state: CheckState | None = None
    """`None`, wenn dort nichts geprüft wird."""
    failed: tuple[str, ...] = ()
    """Wie die roten heißen, jede einmal."""
    passed: tuple[str, ...] = ()
    """Wie die grünen heißen, wenn keine gleichen Namens etwas anderes sagt."""


def judged(checks: Iterable[tuple[str, CheckState]]) -> Checks:
    """Rot geht vor: Läuft daneben noch etwas, wird es davon nicht mehr grün."""
    found = list(checks)
    states = {state for _, state in found}
    order = (CheckState.RED, CheckState.RUNNING, CheckState.CANCELLED, CheckState.GREEN)
    failed = dict.fromkeys(name for name, state in found if state is CheckState.RED and name)
    unsure = {name for name, state in found if state is not CheckState.GREEN} | {""}
    passed = dict.fromkeys(name for name, _ in found if name not in unsure)
    state = next((each for each in order if each in states), None)
    return Checks(state, tuple(failed), tuple(passed))


class Approval(StrEnum):
    GIVEN = "erteilt"
    REFUSED = "abgelehnt"
    PENDING = "steht_aus"


@dataclass(frozen=True, slots=True)
class PullRequest:
    number: int
    title: str
    branch: str
    author: str | None
    """Wie er beim Dienst heißt; `None`, wenn es das Konto nicht mehr gibt."""
    created: datetime
    address: str
    """Seine Seite beim Dienst."""
    checks: Checks = Checks()
    conflict: bool | None = None
    """`None`, solange der Dienst es nicht weiß."""
    approval: Approval | None = None
    """`None`, wenn niemand gefragt ist und niemand etwas gesagt hat."""
    draft: bool = False
    foreign: bool = False
    """Aus einer Kopie des Projekts. Sein Branch kann heißen wie einer von hier."""
    asked: bool = False
    """Ob der Nutzer ihn ansehen soll."""


@dataclass(frozen=True, slots=True)
class Run:
    """Ein Commit auf dem Hauptbranch mit seinen Prüfungen."""

    commit: str
    title: str
    at: datetime
    address: str
    checks: Checks = Checks()


@dataclass(frozen=True, slots=True)
class Desk:
    """Alles, was der Dienst zu einem Projekt sagt."""

    requests: tuple[PullRequest, ...] = ()
    """Die neuesten zuerst."""
    open: int = 0
    """Wie viele offen sind, auch die, die nicht in `requests` stehen."""
    ever: bool = False
    """Ob es hier schon einmal einen gab."""
    branch: str | None = None
    """Wie der Hauptbranch dort heißt; `None` ohne einen Commit."""
    runs: tuple[Run, ...] = ()
    """Die letzten Commits darauf, der neueste zuerst."""
    may_merge: bool = False
    """Ob der Nutzer dort zusammenführen darf."""

    @property
    def waiting(self) -> tuple[PullRequest, ...]:
        """Die auf den Nutzer warten: Er soll sie ansehen, oder ihnen fehlt nur noch er."""
        return tuple(
            each for each in self.requests if each.asked or (self.may_merge and _ready(each))
        )


def _ready(request: PullRequest) -> bool:
    return (
        not request.draft
        and request.conflict is False
        and request.checks.state in (None, CheckState.GREEN)
        and request.approval in (None, Approval.GIVEN)
    )


@dataclass(frozen=True, slots=True)
class Broken:
    """Der Hauptbranch ist rot."""

    first: Run
    """Seit diesem Commit."""
    latest: Run
    """Der neueste, dessen Prüfungen fertig sind."""


def broken(runs: Sequence[Run], before: Broken | None = None) -> Broken | None:
    """Wo noch etwas läuft oder abgebrochen ist, zählt nur, was schon grün wurde: Ist darunter
    alles, was davor rot war, ist es vorbei. `before` ist, was beim letzten Mal galt: Reicht das
    Rote bis zum ältesten Commit, den wir sehen, begann es vielleicht schon früher."""
    red: list[Run] = []
    passed: set[str] = set()
    for run in runs:
        failed = run.checks.failed
        if run.checks.state is CheckState.GREEN or (failed and passed.issuperset(failed)):
            break
        if run.checks.state is CheckState.RED:
            red.append(run)
            passed.clear()
        else:
            passed.update(run.checks.passed)
    else:
        if before and red:
            return Broken(before.first, red[0])
    return Broken(red[-1], red[0]) if red else None


@dataclass(frozen=True, slots=True)
class Seen:
    """Der letzte Stand zu einem Projekt."""

    desk: Desk | None = None
    """`None`, solange der Dienst noch nie geantwortet hat."""
    at: datetime | None = None
    """Wann er zuletzt geantwortet hat."""
    trouble: str | Sentence | None = None
    """Warum es gerade nichts Neues gibt."""
    signed_out: bool = False
    """Ob dafür die Anmeldung fehlt oder nicht mehr gilt."""
    broken: Broken | None = None
    """Der Hauptbranch, solange er rot ist."""

    def still_broken(self, runs: Sequence[Run]) -> Broken | None:
        """Ob er es in der nächsten Antwort noch ist. Was jetzt gilt, zählt dort nur, wenn ein
        Commit von jetzt noch dabei ist: Sonst war dazwischen vielleicht etwas grün, das wir nie
        sahen."""
        known = {run.commit for run in self.desk.runs} if self.desk else set[str]()
        return broken(runs, self.broken if any(run.commit in known for run in runs) else None)
