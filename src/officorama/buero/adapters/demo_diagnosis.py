"""Erfundene Diagnose für die Vorführung. Sie schreibt nichts und misst nichts."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Protocol

from officorama.buero.adapters.claude_fit import NAME
from officorama.buero.domain.readings import Condition, People
from officorama.buero.domain.source_names import source_name
from officorama.buero.domain.unknown import in_one_line, unread
from officorama.buero.ports.sources import Reading
from officorama.diagnose.application.diagnostics import Diagnostics
from officorama.diagnose.application.notebook import Notebook
from officorama.diagnose.domain.trouble import Crash, Fault
from officorama.diagnose.domain.use import OwnUse
from officorama.shared.language import sentence
from officorama.sitzungen.domain.fit import TESTED, Doubt, Finding, Fit, Part

NEWER = "2.2.0"
UPDATED = 40
"""Ab dieser Sekunde des Tages läuft die neuere Version."""
_RUNNING = timedelta(hours=6, minutes=12)
_CRASHED = timedelta(hours=7)
"""So lange vor dem Beginn des Tages, also am Morgen."""


class FitDay(Protocol):
    """Was sie vom Tag der Vorführung braucht."""

    @property
    def duration(self) -> int: ...
    def time(self, elapsed: float) -> datetime: ...
    def people(self, elapsed: float) -> People: ...


class DemoFit:
    """Mit `newer` läuft ab der Sekunde `UPDATED` eine Version, die noch niemand geprüft hat: Bei
    der ersten Person ist der Zustand neu, bei der zweiten fehlen die Tokens."""

    name = NAME
    interval = 1.0

    def __init__(self, day: FitDay, elapsed: Callable[[], float], newer: bool) -> None:
        self._day = day
        self._elapsed = elapsed
        self._newer = newer

    def read(self) -> Reading[Fit]:
        fit = self.at(self._elapsed())
        return Reading(fit, hint=in_one_line(fit))

    def at(self, elapsed: float) -> Fit:
        if not self._newer or elapsed % self._day.duration < UPDATED:
            return Fit(TESTED)
        people = self._day.people(elapsed)
        fit = Fit(NEWER, True, tuple(_found(people)))
        doubts = {
            person.all_sessions[-1]: Doubt(person.office, self._day.time(elapsed))
            for person in people
            if person.all_sessions[-1] in unread(fit)
        }
        return replace(fit, doubts=doubts)


def _found(people: People) -> Iterator[Finding]:
    there = [
        frozenset({person.all_sessions[-1]})
        for person in people
        if person.condition is not Condition.AWAY and person.steerable
    ]
    whats = (
        (Part.STATES, sentence("fit.status_unknown", status="reviewing")),
        (Part.TOKENS, sentence("fit.tokens_missing", fields="cache_read_input_tokens")),
    )
    for sessions, (part, what) in zip(there, whats, strict=False):
        yield Finding(part, what, sessions)


@dataclass(frozen=True, slots=True)
class _DemoProcess:
    begin: datetime

    def use(self) -> OwnUse:
        return OwnUse(0.4, 118, self.begin - _RUNNING)


def demo_crash(begin: datetime) -> Crash:
    places = (
        "officorama/__main__.py:512 in serve_in_window",
        "officorama/buero/application/building.py:301 in open",
    )
    return Crash(begin - _CRASHED, begin - _RUNNING, Fault("MemoryError", places))


def demo_diagnostics(begin: datetime, crash: Crash | None) -> Diagnostics:
    """`begin`: wann der Tag beginnt. Davor ging schon zweimal etwas schief."""
    moments = [begin - timedelta(minutes=minutes) for minutes in (71, 69, 68, 24)]
    times = iter(moments)
    notebook = Notebook(lambda: next(times, begin))
    git = sentence("trouble.source", source=source_name("Git"))
    places = (
        "officorama/buero/application/building.py:141 in read",
        "officorama/git/adapters/git_project.py:88 in worktrees",
    )
    for _ in range(3):
        notebook.note(git, Fault("TimeoutExpired", places))
    notebook.note(sentence("trouble.page"), Fault("TypeError", ("panels/day.mjs:214:31",)))
    system = "Windows-11-10.0.26100, Python 3.14.2"
    return Diagnostics(notebook, _DemoProcess(begin), system, "Beispiel", crash, logs=False)
