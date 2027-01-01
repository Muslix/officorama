"""Welcher Prozess führt welchen Auftrag aus, und wer hat ihn geschickt?

Das Protokoll nennt weder das eine noch das andere. Es endet manchmal ohne Abschluss, und der
Prozess kennt seinen Auftrag nur aus der Zeit: Er beginnt kurz vor der ersten Zeile.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.codex.domain.job import Job
from officorama.sitzungen.domain.helper import SILENT, Stage

WARMING_UP = timedelta(minutes=2)
"""So lange nach dem Start eines Prozesses kann die erste Zeile seines Auftrags kommen."""
SKEW = timedelta(seconds=2)
"""So viel früher als der Prozess darf sie höchstens sein, denn die Uhren runden verschieden."""
UNSEEN = timedelta(seconds=10)
"""So lange kann es dauern, bis ein neuer Prozess in der Messung steht."""


@dataclass(frozen=True, slots=True)
class Run:
    """Ein laufendes Codex."""

    pid: int
    started: datetime
    session: str | None
    """Die Claude-Sitzung, die es gestartet hat."""

    @property
    def key(self) -> tuple[int, datetime]:
        """Windows vergibt Nummern neu."""
        return self.pid, self.started


@dataclass(frozen=True, slots=True)
class Followed:
    job: Job
    stage: Stage
    session: str | None

    @property
    def ended(self) -> datetime | None:
        return None if self.stage is Stage.WORKING else self.job.last


class Runs:
    """Merkt sich je Auftrag seinen Prozess: Ist der weg, weiß es sonst niemand mehr."""

    def __init__(self) -> None:
        self._of: dict[str, Run] = {}
        self._senders: dict[str, str] = {}

    def follow(
        self, jobs: Sequence[Job], runs: Sequence[Run] | None, now: datetime
    ) -> tuple[Followed, ...]:
        """`runs` ist `None`, wenn gerade niemand die Prozesse sieht."""
        known = {job.id for job in jobs}
        working = {job.id for job in jobs if not job.ended}
        self._senders = {job: who for job, who in self._senders.items() if job in known}
        living = {run.key: run for run in runs or ()}
        # Wer fertig ist, kann in einem neuen Prozess weitermachen.
        self._of = {
            job: run
            for job, run in self._of.items()
            if job in working or (job in known and run.key in living)
        }
        for job, run in self._of.items():
            self._of[job] = living.get(run.key, run)
        self._match(jobs, living)
        # Ein Codex mit Oberfläche führt viele Gespräche: Es passt zu jedem, das nach ihm begann.
        shared = [run for run in living.values() if run not in self._of.values()]
        return tuple(self._followed(job, living, shared, runs, now) for job in jobs)

    def _match(self, jobs: Iterable[Job], living: dict[tuple[int, datetime], Run]) -> None:
        """Der Reihe nach: Wer zuerst startete, schrieb auch zuerst."""
        taken = {run.key for run in self._of.values()}
        free = sorted((run for run in living.values() if run.key not in taken), key=_started)
        waiting = [
            job for job in jobs if job.alone and not job.ended and not self._lives(job, living)
        ]
        for job in sorted(waiting, key=lambda job: job.began):
            for run in free:
                if run.started - SKEW <= job.began <= run.started + WARMING_UP:
                    self._of[job.id] = run
                    free.remove(run)
                    break

    def _lives(self, job: Job, living: dict[tuple[int, datetime], Run]) -> bool:
        return job.id in self._of and self._of[job.id].key in living

    def _followed(
        self,
        job: Job,
        living: dict[tuple[int, datetime], Run],
        shared: Sequence[Run],
        runs: Sequence[Run] | None,
        now: datetime,
    ) -> Followed:
        hosts = [] if job.alone else [run for run in shared if run.started - SKEW <= job.began]
        senders = {run.session for run in hosts}
        if job.id in self._of:
            senders = {self._of[job.id].session}
        if len(senders) == 1 and (sender := senders.pop()) and not job.nested:
            self._senders[job.id] = sender
        stage = job.ended
        if stage is None:
            # Dass ein Codex mit Oberfläche läuft, heißt nicht, dass es dieses Gespräch noch führt.
            hosted = bool(hosts) and job.busy
            works = self._lives(job, living) or hosted or self._may_work(job, runs, now)
            stage = Stage.WORKING if works else Stage.ABORTED
        return Followed(job, stage, self._senders.get(job.id))

    def _may_work(self, job: Job, runs: Sequence[Run] | None, now: datetime) -> bool:
        """Zu ihm ist kein laufender Prozess bekannt."""
        silent = now - job.last
        if runs is None:  # Fällt nur eine Messung aus, läuft weiter, was eben noch lief.
            return job.id in self._of or silent <= SILENT
        if job.id in self._of:
            return False
        return silent <= (SILENT if runs else UNSEEN)


def _started(run: Run) -> datetime:
    return run.started


def of_today(followed: Followed, now: datetime) -> bool:
    """Was läuft oder heute aufhörte."""
    ended = followed.ended
    return ended is None or ended.astimezone(now.tzinfo).date() == now.date()
