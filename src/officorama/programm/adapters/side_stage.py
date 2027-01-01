"""Ein zweiter, kleiner Server im selben Programm, solange jemand hinsieht: die Vorführung neben dem
echten Büro (ADR 0089).

Er hat einen eigenen freien Port. Darum bekommt die Seite dort nichts von dem mit, was sich der
Browser für das echte Büro merkt, und ihr Kennzeichen gilt nur dort.
"""

import logging
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock, Thread
from typing import Protocol

from officorama.programm.adapters.local_port import claim
from officorama.programm.domain.stage import StageError

logger = logging.getLogger(__name__)


class StageServer(Protocol):
    started: bool
    should_exit: bool

    def run(self, sockets: list[socket.socket] | None = None) -> None: ...


@dataclass(frozen=True, slots=True)
class Play:
    server: StageServer
    watched: Callable[[], bool]
    """Ob gerade jemand hinsieht."""


@dataclass(frozen=True, slots=True)
class Patience:
    """Alle Zeiten in Sekunden."""

    start: float = 10.0
    """So lange darf es dauern, bis er antwortet."""
    unwatched: float = 60.0
    """Sieht so lange niemand hin, hört er auf."""
    pause: float = 1.0
    end: float = 5.0


@dataclass(frozen=True, slots=True)
class _Running:
    kind: str
    address: str
    server: StageServer
    thread: Thread

    @property
    def open(self) -> bool:
        return self.thread.is_alive() and not self.server.should_exit


class SideStage:
    def __init__(
        self, host: str, build: Callable[[str, int], Play], patience: Patience | None = None
    ) -> None:
        """`build`: was auf diesem Port zu sehen ist, je Art eines."""
        self._host = host
        self._build = build
        self._patience = patience or Patience()
        self._running: _Running | None = None
        self._lock = Lock()

    def open(self, kind: str) -> str:
        """Die Adresse. Läuft diese Art schon, ist es dieselbe. Wirft `StageError`."""
        with self._lock:
            if self._running and self._running.open and self._running.kind == kind:
                return self._running.address
            self._end()
            self._running = self._begin(kind)
            return self._running.address

    def close(self) -> None:
        with self._lock:
            self._end()

    def _begin(self, kind: str) -> _Running:
        claimed = claim(self._host, 0)
        if claimed is None:
            raise StageError
        port: int = claimed.getsockname()[1]
        play = self._build(kind, port)
        # Niemand wartet beim Beenden auf ihn.
        thread = Thread(target=self._run, args=(play, claimed), name="vorfuehrung", daemon=True)
        running = _Running(kind, f"http://{self._host}:{port}/", play.server, thread)
        thread.start()
        until = time.monotonic() + self._patience.start
        while not play.server.started:
            if not thread.is_alive() or time.monotonic() > until:
                play.server.should_exit = True
                raise StageError
            time.sleep(0.02)
        Thread(target=self._watch, args=(running, play.watched), daemon=True).start()
        return running

    @staticmethod
    def _run(play: Play, claimed: socket.socket) -> None:
        with claimed:
            try:
                play.server.run(sockets=[claimed])
            except Exception, SystemExit:  # uvicorn beendet sich mit `SystemExit`.
                logger.exception("Die Vorführung ist abgebrochen")

    def _watch(self, running: _Running, watched: Callable[[], bool]) -> None:
        last = time.monotonic()
        while running.open:
            time.sleep(self._patience.pause)
            if watched():
                last = time.monotonic()
            elif time.monotonic() - last > self._patience.unwatched:
                running.server.should_exit = True

    def _end(self) -> None:
        if self._running:
            self._running.server.should_exit = True
            self._running.thread.join(self._patience.end)
            self._running = None
