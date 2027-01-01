"""Welche Sitzungen leben? Einträge beendeter bleiben in der Sitzungsliste oft liegen."""

from dataclasses import dataclass, replace
from datetime import datetime
from threading import Lock

from officorama.shared.language import Sentence
from officorama.sitzungen.domain.session import Session, moment_of
from officorama.sitzungen.ports.processes import Processes
from officorama.sitzungen.ports.registry import SessionRegistry


@dataclass(frozen=True, slots=True)
class Running:
    """Wer läuft, und ob das alle sind."""

    sessions: tuple[Session, ...] = ()
    hint: Sentence | None = None
    """Was mit der Sitzungsliste nicht stimmt, als Satzteil für `quellen` im Stand."""
    complete: bool = True
    """Falsch, wenn vielleicht noch eine läuft, die hier fehlt."""


class RunningSessions:
    """Aus jedem Thread. Eine für das ganze Büro: Sie merkt sich, wen sie schon gesehen hat."""

    def __init__(self, registry: SessionRegistry, processes: Processes) -> None:
        self._registry = registry
        self._processes = processes
        self._lock = Lock()
        self._seen: dict[tuple[int, int], Session] = {}
        """Je Prozess, also Nummer und Startzeit, der letzte Eintrag."""

    def read(self) -> Running:
        """Nur lebende, jede mit der wirklichen Startzeit ihres Prozesses."""
        with self._lock:
            living: dict[tuple[int, int], Session] = {}
            timeless = False
            for session in self._registry.sessions():
                started = self._processes.started(session.pid)
                if started is not None and _is_hers(session, started):
                    living[session.pid, started] = replace(session, started=started)
                elif started is not None and session.started is None and not session.updated_ms:
                    timeless = True  # Ob ihr Prozess noch derselbe ist, lässt sich nicht sagen.
            for (pid, started), session in self._seen.items():
                # Ihre Datei wird gerade neu geschrieben. Deshalb steht niemand auf und geht.
                if (pid, started) not in living and self._processes.started(pid) == started:
                    living[pid, started] = session
            self._seen = living
            hint = self._registry.hint()
            complete = self._is_complete(hint) and not timeless
            return Running(tuple(living.values()), hint, complete)

    def _is_complete(self, hint: Sentence | None) -> bool:
        unclear = self._registry.unclear()
        if hint is not None and not unclear:
            return False  # Es gibt keine Liste, oder sie sieht ganz anders aus.
        known = {pid for pid, _ in self._seen}
        return not any(
            self._may_run(pid, changed) for pid, changed in unclear.items() if pid not in known
        )

    def _may_run(self, pid: int, changed: datetime | None) -> bool:
        """Auch ein unverständlicher Eintrag bleibt liegen, etwa wenn der PC abstürzt."""
        started = self._processes.started(pid)
        return started is not None and (changed is None or moment_of(started) <= changed)


def _is_hers(session: Session, started: int) -> bool:
    """Windows vergibt Nummern neu: Der Prozess kann längst ein anderer sein."""
    if session.started is not None:
        return session.started == started
    # Ohne Startzeit im Eintrag: Wer erst nach dessen letzter Änderung begann, ist ein Fremder.
    return moment_of(started) <= session.updated
