"""Misst laufend: hält die letzten Aufnahmen und weiß, wem welcher Prozess gehört."""

import time
from collections import deque
from collections.abc import Callable, Collection
from dataclasses import dataclass, replace

from officorama.last.domain.codex import CodexRun, codex_runs
from officorama.last.domain.godot import Godot, GodotRun
from officorama.last.domain.heavy import HeavyRun, heavy_runs
from officorama.last.domain.processes import ENDED, Owner, Snapshot, owner_of
from officorama.last.domain.programs import takes_godot_place
from officorama.last.domain.usage import Usage, measure
from officorama.last.ports.source import LoadSource, SessionList

SMOOTHED = 3
"""Über so viele Messungen gemittelt, springt die Anzeige nicht."""
FIRST_WAIT = 1.0
"""Sekunden zwischen den ersten zwei Aufnahmen, denn eine allein sagt nichts über die CPU."""

type _Key = tuple[int, int]
"""Nummer und Startzeit: Erst beide zusammen meinen immer denselben Prozess."""


@dataclass(frozen=True, slots=True)
class Measurement:
    usage: Usage
    godot: Godot
    codex: tuple[CodexRun, ...] = ()
    heavy: tuple[HeavyRun, ...] = ()


class Meter:
    def __init__(
        self,
        source: LoadSource,
        registry: SessionList,
        wait: Callable[[float], None] = time.sleep,
        limited: Callable[[], Collection[str]] = frozenset,
    ) -> None:
        """`limited`: von welchen Programmen nicht beliebig viele zugleich laufen sollen."""
        self._source = source
        self._registry = registry
        self._wait = wait
        self._limited = limited
        self._snapshots: deque[Snapshot] = deque(maxlen=SMOOTHED + 1)
        self._sessions: dict[_Key, Owner] = {}
        self._processes: dict[str, _Key] = {}
        """Zu jeder Kennung, die es gab, der letzte Prozess mit ihr. Nach `/clear` meinen mehrere
        denselben, nach dem Fortsetzen meint dieselbe einen anderen."""

    def measure(self) -> Measurement:
        if not self._snapshots:
            self._snapshots.append(self._source.snapshot())
            self._wait(FIRST_WAIT)
        after = self._source.snapshot()
        self._snapshots.append(after)
        self._remember_sessions(after)
        roots = {key[0]: owner for key, owner in self._sessions.items() if _lives(key, after)}
        known = {session: self._owner(key, after) for session, key in self._processes.items()}
        return Measurement(
            usage=measure(tuple(self._snapshots), roots, known),
            godot=self._godot(after, roots, known),
            codex=codex_runs(after.processes, roots, known),
            heavy=heavy_runs(after.processes, self._limited(), roots, known),
        )

    def _remember_sessions(self, after: Snapshot) -> None:
        """Gemerkt, damit eine Zeile nicht verschwindet, während ihre Datei neu geschrieben wird."""
        for session in self._registry.sessions():
            process = after.processes.get(session.pid)
            if process is not None and session.started in (None, process.started):
                key = (process.pid, process.started)
                self._sessions[key] = Owner(session.id, session.name, session.folder)
                self._processes[session.id] = key

    def _owner(self, key: _Key, after: Snapshot) -> Owner:
        """Die Sitzung zu einer geerbten Kennung, auch wenn sie inzwischen anders heißt.

        Ist ihr Prozess beendet, läuft sie vielleicht in einem neuen weiter, und dort kann sie
        wieder eine andere Kennung bekommen haben. Jeder Schritt führt zu einem späteren Prozess.
        """
        while not _lives(key, after):
            owner = self._sessions[key]
            later = self._processes[owner.session]
            if later == key:
                return replace(owner, name=owner.name + ENDED)
            key = later
        return self._sessions[key]

    def _godot(self, after: Snapshot, roots: dict[int, Owner], known: dict[str, Owner]) -> Godot:
        running = sorted(
            (GodotRun(process.started, process.pid), process)
            for process in after.processes.values()
            if takes_godot_place(process.name)
        )
        return Godot(
            running=tuple(
                (run, owner_of(process, after.processes, roots, known)) for run, process in running
            )
        )


def _lives(key: _Key, snapshot: Snapshot) -> bool:
    pid, started = key
    process = snapshot.processes.get(pid)
    return process is not None and process.started == started
