"""Verfolgt die Aufträge an Codex, für die Quelle „Helfer“ (ADR 0044)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.codex.domain.entries import Limits
from officorama.codex.domain.job import JobLog
from officorama.codex.domain.runs import Followed, Run, Runs, of_today
from officorama.codex.ports.rollouts import Rollouts


@dataclass(frozen=True, slots=True)
class Look:
    jobs: tuple[Followed, ...] = ()
    """Die laufen oder heute aufhörten, aus allen Ordnern dieses PCs."""
    limits: Limits | None = None
    """Der neueste Stand, den ein Auftrag nannte."""
    unreadable: bool = False
    strange: bool = False
    """Eine Datei hat Zeilen, aber ihre erste ist nicht zu verstehen: Das Format ist wohl neu."""


class CodexFollower:
    """Ruft immer derselbe Thread."""

    def __init__(self, rollouts: Rollouts, now: Callable[[], datetime]) -> None:
        self._rollouts = rollouts
        self._now = now
        self._logs: dict[str, JobLog] = {}
        self._runs = Runs()

    def look(self, runs: Sequence[Run] | None) -> Look:
        """`runs` von vor diesem Aufruf: Endet ein Auftrag gerade, steht sein Abschluss dann schon
        im Protokoll. `None`, wenn niemand die Prozesse sieht."""
        now = self._now()
        round_ = self._rollouts.read(now)
        self._logs = {file: log for file, log in self._logs.items() if file in round_.files}
        for page in round_.pages:
            if page.afresh:
                self._logs[page.file] = JobLog()
            for entry in page.entries:
                self._logs[page.file].add(entry)
        found = [log.job() for log in self._logs.values()]
        jobs = [job for job in found if job]
        limits = [job.limits for job in jobs if job.limits]
        return Look(
            jobs=tuple(each for each in self._runs.follow(jobs, runs, now) if of_today(each, now)),
            limits=max(limits, key=lambda each: each.measured, default=None),
            unreadable=round_.unreadable,
            strange=len(jobs) < len(found),
        )
