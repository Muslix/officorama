"""Was dieser Prozess selbst an CPU und RAM braucht."""

import time
from collections.abc import Callable
from datetime import datetime
from threading import Lock

import psutil

from officorama.diagnose.domain.use import OwnUse
from officorama.diagnose.ports.machine import OwnProcess

MIB = 1024 * 1024
SHORTEST = 1.0
"""Sekunden. Über weniger gemessen, springt der Wert."""


class ThisProcess(OwnProcess):
    """Misst nur, wenn jemand fragt, und dann seit dem vorigen Mal."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._process = psutil.Process()
        self._clock = clock
        self._lock = Lock()
        self._begun = self._process.create_time()
        self._before = (self._begun, 0.0)
        self._cpu = 0.0

    def use(self) -> OwnUse:
        with self._lock:
            now, spent = self._clock(), sum(self._process.cpu_times()[:2])
            at, before = self._before
            if now - at >= SHORTEST:
                self._cpu = 100 * (spent - before) / (now - at) / (psutil.cpu_count() or 1)
                self._before = now, spent
            return OwnUse(
                max(0.0, self._cpu),
                self._process.memory_info().rss // MIB,
                datetime.fromtimestamp(self._begun).astimezone(),
            )
