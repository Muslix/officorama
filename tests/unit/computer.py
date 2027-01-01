"""Ein erfundener Rechner für Tests rund um die Last."""

from collections.abc import Mapping
from datetime import datetime

from officorama.last.domain.processes import Gpu, Memory, Process, Snapshot
from officorama.shared.language import Sentence
from officorama.sitzungen.domain.session import Session, Status

MIB = 1024 * 1024
MEMORY = Memory(ram_used=0, ram_total=1000 * MIB, vram_used=None, vram_total=1000 * MIB)


def process(pid: int, parent: int = 0, started: int = 10, **values: object) -> Process:
    base: dict[str, object] = {"name": f"p{pid}.exe", "cpu_time": 0, "ram": 0, "session_hint": None}
    return Process(pid=pid, parent_pid=parent, started=started, **(base | values))  # pyright: ignore[reportArgumentType]


def snapshot(
    taken: int,
    *processes: Process,
    idle: int = 0,
    gpu: Mapping[int, Gpu] | None = None,
    memory: Memory = MEMORY,
) -> Snapshot:
    """Ein Rechner mit einem Kern."""
    return Snapshot(taken, 1, idle, {each.pid: each for each in processes}, gpu or {}, memory)


def session(identifier: str, pid: int, started: int | None = 10, **values: object) -> Session:
    base: dict[str, object] = {
        "name": identifier.title(),
        "folder": "D:\\Hafen",
        "status": Status.BUSY,
        "address": None,
        "updated_ms": 0,
    }
    return Session(id=identifier, pid=pid, started=started, **(base | values))  # pyright: ignore[reportArgumentType]


class FakeComputer:
    """Liefert die Aufnahmen der Reihe nach, die letzte immer wieder."""

    def __init__(self, *snapshots: Snapshot) -> None:
        self.snapshots = list(snapshots)

    def snapshot(self) -> Snapshot:
        return self.snapshots.pop(0) if len(self.snapshots) > 1 else self.snapshots[0]


class FakeRegistry:
    def __init__(self, *sessions: Session) -> None:
        self.entries = list(sessions)
        self.trouble: Sentence | None = None
        self.garbled: Mapping[int, datetime | None] = {}

    def sessions(self) -> list[Session]:
        return self.entries

    def hint(self) -> Sentence | None:
        return self.trouble

    def unclear(self) -> Mapping[int, datetime | None]:
        return self.garbled


class FakeLock:
    def __init__(self, gate: bool = False, both: bool = False) -> None:
        self._gate, self._both = gate, both

    def gate(self) -> bool:
        return self._gate

    def both(self) -> bool:
        return self._both


def no_wait(_seconds: float) -> None:
    """Zwischen den ersten Aufnahmen nicht wirklich warten."""
