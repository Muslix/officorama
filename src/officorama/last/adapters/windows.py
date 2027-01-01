"""Messung auf dem echten Windows-PC.

- Prozesse: ein einziger Aufruf von `NtQuerySystemInformation` liefert Eltern, Startzeit,
  CPU-Zeit und privaten Arbeitssatz aller Prozesse (die Zahl aus dem Task-Manager), am 28.12.2026
  gemessen 9 ms bei 563 Prozessen. `psutil.process_iter` brauchte fast 7 Sekunden.
- Umgebung: nur einmal je neuem Prozess, über psutil. Fremde Prozesse verweigern den Zugriff.
- GPU: Leistungsindikatoren über PDH. Die erste Abfrage dauert etwa 0,4 s, jede weitere rund 1 ms.
- Zeit: ohne die Stunden, die der PC schläft. In denen läuft auch der Leerlauf nicht weiter, und der
  Rechner sähe nach dem Aufwachen voll ausgelastet aus.
"""

import ctypes
import logging
import os
from collections import defaultdict
from collections.abc import Collection
from ctypes import wintypes

import psutil

from officorama.last.adapters.windows_cards import real_cards
from officorama.last.domain.cards import borrowing, engine_of, luid_of, total_memory
from officorama.last.domain.processes import Gpu, Memory, Process, Snapshot

logger = logging.getLogger(__name__)

_PROCESS_INFORMATION = 5
_LENGTH_MISMATCH = 0xC0000004
_PDH_FMT_DOUBLE = 0x200
_PDH_MORE_DATA = 0x800007D2
_PDH_VALID = (0, 1)
"""Ein Prozess, der gerade erst begonnen hat, steht schon da, aber noch ohne gültigen Wert."""
_VARIABLE = "CLAUDE_CODE_SESSION_ID"


class _ProcessInformation(ctypes.Structure):
    """SYSTEM_PROCESS_INFORMATION (x64) bis zum letzten Feld, das wir brauchen."""

    _fields_ = (
        ("next_entry", wintypes.ULONG),
        ("threads", wintypes.ULONG),
        ("private_working_set", ctypes.c_longlong),
        ("hard_faults", wintypes.ULONG),
        ("threads_high", wintypes.ULONG),
        ("cycles", ctypes.c_ulonglong),
        ("created", ctypes.c_longlong),
        ("user_time", ctypes.c_longlong),
        ("kernel_time", ctypes.c_longlong),
        ("name_length", wintypes.USHORT),
        ("name_maximum", wintypes.USHORT),
        ("name", ctypes.c_void_p),
        ("base_priority", wintypes.LONG),
        ("pid", ctypes.c_void_p),
        ("parent_pid", ctypes.c_void_p),
    )


class _CounterValue(ctypes.Structure):
    _fields_ = (("status", wintypes.DWORD), ("value", ctypes.c_double))


class _CounterItem(ctypes.Structure):
    _fields_ = (("name", wintypes.LPWSTR), ("value", _CounterValue))


class GpuCounters:
    """Eine offene PDH-Abfrage; Prozentwerte brauchen zwei Abfragen hintereinander."""

    def __init__(self, borrowing: Collection[int] = ()) -> None:
        """`borrowing`: Kennungen von Karten, deren Speicher nicht zählt."""
        self._borrowing = borrowing
        self._pdh = ctypes.WinDLL("pdh.dll")
        self._query = wintypes.HANDLE()
        self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query))
        self._engines = self._add(r"\GPU Engine(*)\Utilization Percentage")
        self._memory = self._add(r"\GPU Process Memory(*)\Dedicated Usage")
        self._cards = self._add(r"\GPU Adapter Memory(*)\Dedicated Usage")
        if self._engines is None:
            # Vor WDDM 2.0. Die Warnung steht auch in der Diagnose.
            logger.warning("Windows misst die Grafikkarte hier nicht, GPU steht immer auf 0 %")
        self._pdh.PdhCollectQueryData(self._query)

    def _add(self, path: str) -> wintypes.HANDLE | None:
        counter = wintypes.HANDLE()
        status = self._pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(counter))
        return counter if status == 0 else None

    def read(self) -> dict[int, Gpu]:
        self._pdh.PdhCollectQueryData(self._query)
        engines: defaultdict[int, defaultdict[str, float]] = defaultdict(lambda: defaultdict(float))
        for name, value in self._values(self._engines):
            if value > 0:
                engines[_pid(name)][engine_of(name)] += value
        memory: defaultdict[int, int] = defaultdict(int)
        for name, value in self._values(self._memory):
            if luid_of(name) not in self._borrowing:
                memory[_pid(name)] += int(value)
        return {
            pid: Gpu(engines=dict(engines.get(pid, {})), memory=memory.get(pid, 0))
            for pid in engines.keys() | memory.keys()
        }

    def memory_used(self) -> int | None:
        """Belegter Speicher aller Karten mit eigenem bei der letzten Abfrage."""
        values = self._values(self._cards)
        if not values:
            return None
        return int(sum(value for name, value in values if luid_of(name) not in self._borrowing))

    def cards(self) -> set[int]:
        """Kennungen aller Karten, die Windows bei der letzten Abfrage führte."""
        found = (luid_of(name) for name, _ in self._values(self._cards))
        return {luid for luid in found if luid is not None}

    def _values(self, counter: wintypes.HANDLE | None) -> list[tuple[str, float]]:
        if counter is None:
            return []
        size, count = wintypes.DWORD(0), wintypes.DWORD(0)
        arguments = (counter, _PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count))
        status = self._pdh.PdhGetFormattedCounterArrayW(*arguments, None) & 0xFFFFFFFF
        if status != _PDH_MORE_DATA:
            return []
        buffer = (ctypes.c_byte * size.value)()
        if self._pdh.PdhGetFormattedCounterArrayW(*arguments, buffer) != 0:
            return []
        items = ctypes.cast(buffer, ctypes.POINTER(_CounterItem))
        return [
            (items[i].name, items[i].value.value)
            for i in range(count.value)
            if items[i].value.status in _PDH_VALID
        ]


def _pid(instance: str) -> int:
    """`pid_24220_luid_…` → 24220."""
    return int(instance.split("_", 2)[1])


class WindowsLoadSource:
    def __init__(self) -> None:
        self._ntdll = ctypes.WinDLL("ntdll.dll")
        self._clock = ctypes.WinDLL("kernelbase.dll").QueryUnbiasedInterruptTimePrecise
        self._clock.restype = None
        cards = real_cards()
        # Nach den Karten: Scheitern sie, bleibt keine Abfrage offen.
        self._gpu = GpuCounters(borrowing(cards))
        self._vram_total = total_memory(cards, self._gpu.cards())
        self._size = 1 << 20
        self._hints: dict[tuple[int, int], str | None] = {}

    def snapshot(self) -> Snapshot:
        taken = ctypes.c_ulonglong(0)
        self._clock(ctypes.byref(taken))
        idle_time, found = self._processes()
        processes = {process.pid: process for process in found}
        alive = {(process.pid, process.started) for process in found}
        self._hints = {key: hint for key, hint in self._hints.items() if key in alive}
        gpu = self._gpu.read()
        ram = psutil.virtual_memory()
        return Snapshot(
            taken=taken.value,
            cores=os.cpu_count() or 1,
            idle_time=idle_time,
            processes=processes,
            gpu=gpu,
            memory=Memory(
                ram_used=ram.total - ram.available,
                ram_total=ram.total,
                vram_used=self._gpu.memory_used(),
                vram_total=self._vram_total,
            ),
        )

    def _processes(self) -> tuple[int, list[Process]]:
        """Die Zeit im Leerlauf und alle Prozesse, aus derselben Abfrage."""
        buffer = self._query()
        found: list[Process] = []
        idle_time = 0
        offset = 0
        while True:
            entry = _ProcessInformation.from_buffer(buffer, offset)
            pid = entry.pid or 0
            if pid == 0:  # Windows führt den Leerlauf als Prozess 0.
                idle_time = entry.user_time + entry.kernel_time
            else:
                name = ctypes.wstring_at(entry.name, entry.name_length // 2) if entry.name else ""
                found.append(
                    Process(
                        pid=pid,
                        parent_pid=entry.parent_pid or 0,
                        name=name,
                        started=entry.created,
                        cpu_time=entry.user_time + entry.kernel_time,
                        ram=entry.private_working_set,
                        session_hint=self._hint(pid, entry.created),
                    )
                )
            if entry.next_entry == 0:
                return idle_time, found
            offset += entry.next_entry

    def _query(self) -> ctypes.Array[ctypes.c_char]:
        while True:
            buffer = ctypes.create_string_buffer(self._size)
            needed = wintypes.ULONG(0)
            status = self._ntdll.NtQuerySystemInformation(
                _PROCESS_INFORMATION, buffer, self._size, ctypes.byref(needed)
            )
            if status & 0xFFFFFFFF != _LENGTH_MISMATCH:
                if status != 0:
                    raise OSError(f"NtQuerySystemInformation: 0x{status & 0xFFFFFFFF:08x}")
                return buffer
            self._size = needed.value + (1 << 18)

    def _hint(self, pid: int, started: int) -> str | None:
        key = (pid, started)
        if key not in self._hints:
            try:
                self._hints[key] = psutil.Process(pid).environ().get(_VARIABLE)
            except psutil.Error, OSError:
                self._hints[key] = None
        return self._hints[key]
