"""Führt einen Branch zusammen: holen, zusammenführen, prüfen, pushen, nachziehen (ADR 0063).

Bis zum Push ist alles nur im eigenen Worktree und lässt sich jederzeit wegwerfen.
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from threading import Event, Lock

from officorama.git.domain.merging import (
    TRIES,
    Failure,
    Landing,
    Local,
    Merged,
    MergeError,
    Stage,
    There,
    Wanted,
)
from officorama.git.ports.bench import Bench
from officorama.shared.language import sentence

_RED = (Failure.RED, Failure.SLOW)


class Course:
    """Wie weit es ist. Aus jedem Thread."""

    def __init__(self, still: Callable[[], bool] = lambda: True) -> None:
        self.still = still
        """Ob es noch gewollt ist. Gefragt wird unmittelbar vor dem Push."""
        self.stopped = Event()
        self.stage = Stage.FETCHING
        self.attempt = 1
        self.output = ""
        self._lock = Lock()

    def cancel(self) -> bool:
        """`False`, wenn es dafür zu spät ist: Der Push läuft schon."""
        with self._lock:
            if self.stage is Stage.PUSHING:
                return False
            self.stopped.set()
            return True

    def enter(self, stage: Stage) -> None:
        with self._lock:
            if self.stopped.is_set():
                raise cancelled()
            self.stage = stage

    def hear(self, output: str) -> None:
        self.output = output


def cancelled() -> MergeError:
    return MergeError(Failure.CANCELLED, sentence("merge.cancelled"))


class Merging:
    def __init__(self, bench: Bench) -> None:
        self._bench = bench

    def merge(
        self,
        project: Path,
        wanted: Wanted,
        course: Course,
        landed: Callable[[Landing], None],
        free: Callable[[], bool],
    ) -> Merged:
        """Wirft `MergeError`, dann ist nichts zusammengeführt. `landed` erfährt es, sobald der
        Commit bei `origin` ist, auch einen von vor einem Absturz, und darf ihn zweimal erfahren.
        `free` sagt, ob niemand im Hauptordner arbeitet. Je Projekt nie zweimal zugleich."""
        self._bench.tidy(project)
        try:
            landing, already = self._landing(project, wanted, course, landed)
            landed(landing)
            self._bench.note(project, None)
            behind = self._bench.catch_up(project, landing, free)
            return Merged(landing, already, behind, course.output)
        finally:
            self._bench.tidy(project)

    def resume(self, project: Path, landed: Callable[[Landing], None]) -> None:
        """Räumt nach einem Absturz auf. Kam der Push noch an, erfährt `landed` es. Fragt nur das
        Repo hier; weiß das es nicht, fragt der nächste Klick `origin`."""
        self._bench.tidy(project)
        landing = self._bench.noted(project)
        if landing and self._bench.known_there(project, landing):
            landed(landing)
            self._bench.note(project, None)

    def still_checked(self, project: Path, branch: str, approved: datetime) -> bool | None:
        """Ob sein „gut“ von damals noch gilt: Seither kam höchstens der Hauptbranch herein, und
        keine seiner Dateien änderte sich. `None`, wenn Git es hier nicht weiß. Fragt niemanden."""
        try:
            local = self._bench.local(project, branch, approved)
            if local.approved is None:
                return None
            base = f"refs/remotes/origin/{local.main}"
            return self._bench.carried(project, base, local.approved, local.tip)
        except MergeError:
            return None

    def _landing(
        self,
        project: Path,
        wanted: Wanted,
        course: Course,
        landed: Callable[[Landing], None],
    ) -> tuple[Landing, bool]:
        tip = wanted.tip
        for attempt in range(1, TRIES + 1):
            course.attempt = attempt
            course.enter(Stage.FETCHING)
            local = self._bench.local(project, wanted.branch, wanted.approved)
            tip = tip or local.tip
            _ready(wanted.branch, local, tip)
            there = self._bench.there(project, local, wanted.branch, course.stopped)
            base = _pushed(wanted.branch, local, there)
            self._bench.fetch(project, local, course.stopped)
            self._settle(project, base, landed)
            if local.approved and not self._bench.carried(project, base, local.approved, tip):
                raise _obstacle("merge.went_on", branch=wanted.branch)
            if came_with := self._bench.arrival(project, base, tip):
                return Landing(wanted.ticket, wanted.branch, came_with, local.main), True
            commit = self._tried(project, wanted, base, tip, course)
            landing = Landing(wanted.ticket, wanted.branch, commit, local.main)
            if not course.still():
                raise _obstacle("merge.not_approved", number=wanted.ticket)
            course.enter(Stage.PUSHING)
            if self._pushed(project, landing):
                return landing, False
            course.stage = Stage.FETCHING
        raise MergeError(Failure.MOVED, sentence("merge.moved", tries=TRIES))

    def _tried(self, project: Path, wanted: Wanted, base: str, tip: str, course: Course) -> str:
        course.enter(Stage.JOINING)
        commit = self._bench.join(project, base, tip, wanted.message, course.stopped)
        if wanted.check:
            course.enter(Stage.CHECKING)
            try:
                self._checked(project, wanted.check, wanted.limit, course)
            except MergeError as error:
                if wanted.blames and error.failure in _RED:
                    self._acquit(project, wanted.check, wanted.limit, base, course)
                raise
        return commit

    def _checked(self, project: Path, check: str, limit: float, course: Course) -> None:
        course.hear("")
        course.hear(self._bench.check(project, check, limit, course.stopped, course.hear))

    def _acquit(self, project: Path, check: str, limit: float, base: str, course: Course) -> None:
        """Wirft `Failure.MAIN_RED`, wenn es am Hauptbranch liegt und nicht am Branch."""
        course.enter(Stage.CHECKING_MAIN)
        self._bench.stand(project, base, course.stopped)
        try:
            self._checked(project, check, limit, course)
        except MergeError as error:
            if error.failure not in _RED:
                raise
            why = sentence("merge.main_red")
            raise MergeError(Failure.MAIN_RED, why, output=error.output) from None

    def _pushed(self, project: Path, landing: Landing) -> bool:
        self._bench.note(project, landing)
        try:
            arrived = self._bench.push(project, landing)
        except MergeError as error:
            # Bei einer Störung kann er trotzdem angekommen sein. Das klärt der nächste Klick.
            if error.failure is not Failure.TROUBLE:
                self._bench.note(project, None)
            raise
        if not arrived:
            self._bench.note(project, None)
        return arrived

    def _settle(self, project: Path, base: str, landed: Callable[[Landing], None]) -> None:
        """Was vor einem Absturz unterwegs war, ist jetzt da oder kommt nicht mehr."""
        before = self._bench.noted(project)
        if before is None:
            return
        if self._bench.arrival(project, base, before.commit):
            landed(before)
        self._bench.note(project, None)


def _ready(branch: str, local: Local, tip: str) -> None:
    if local.changed:
        raise _obstacle("merge.uncommitted", branch=branch, count=local.changed)
    if local.midway:
        raise _obstacle("merge.midway", branch=branch)
    if local.tip != tip:
        raise _obstacle("merge.went_on", branch=branch)


def _pushed(branch: str, local: Local, there: There) -> str:
    """Wo der Hauptbranch bei `origin` steht."""
    if there.main is None:
        raise _obstacle("merge.no_main_there", main=local.main)
    if there.branch != local.tip:
        raise _obstacle("merge.not_pushed", branch=branch)
    return there.main


def _obstacle(key: str, **values: str | int) -> MergeError:
    return MergeError(Failure.OBSTACLE, sentence(key, **values))
