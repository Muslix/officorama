"""Läuft nur auf dem PC: misst wirklich."""

import os
import subprocess
import sys
import time
from collections.abc import Iterator

import psutil
import pytest

from officorama import __main__ as command_line
from officorama.last.adapters.windows import GpuCounters, WindowsLoadSource
from officorama.last.adapters.windows_cards import descriptions, real_cards
from officorama.last.application.meter import Meter
from officorama.last.domain.usage import OTHERS, Program
from tests.unit.computer import FakeLock, FakeRegistry, session

pytestmark = pytest.mark.windows

BUSY = "import time\nend = time.time() + 60\nwhile time.time() < end: pass"
SESSION = "sitzung-im-test"


@pytest.fixture
def claude() -> Iterator[subprocess.Popen[bytes]]:
    """Steht für den Prozess einer Sitzung. Er tut nichts und hat selbst keine Kinder."""
    process = subprocess.Popen(["ping", "-n", "120", "127.0.0.1"], stdout=subprocess.DEVNULL)
    yield process
    process.kill()
    process.wait()


def test_a_child_appears_at_its_session_by_the_variable_and_disappears_after_its_end(
    claude: subprocess.Popen[bytes],
) -> None:
    source = WindowsLoadSource()
    started = source.snapshot().processes[claude.pid].started
    meter = Meter(source, FakeRegistry(session(SESSION, claude.pid, started)), FakeLock())

    def programs() -> dict[str, Program]:
        # Auf dem PC können daneben echte Sitzungen laufen.
        rows = meter.measure().usage.rows
        [row] = [row for row in rows if row.owner and row.owner.session == SESSION]
        return {program.name: program for program in row.programs}

    assert "Python" not in programs()
    # Kein Kind des Prozesses der Sitzung: Nur die geerbte Variable verrät, wem es gehört.
    environment = os.environ | {"CLAUDE_CODE_SESSION_ID": SESSION}
    child = subprocess.Popen([sys.executable, "-c", BUSY], env=environment)
    try:
        time.sleep(3)
        found = programs()["Python"]
        one_core = 100 / (os.cpu_count() or 1)
        assert found.load.cpu > one_core * 0.3
        assert found.load.ram > 1024 * 1024
    finally:
        child.kill()
        child.wait()
    end = time.monotonic() + 10
    while "Python" in (left := programs()) and time.monotonic() < end:
        time.sleep(0.2)
    assert "Python" not in left


def test_all_rows_together_are_the_real_computer() -> None:
    usage = Meter(WindowsLoadSource(), FakeRegistry(), FakeLock()).measure().usage
    assert usage.rows[-1].name == OTHERS
    assert sum(row.load.ram for row in usage.rows) == pytest.approx(usage.machine.ram, abs=1024)
    assert sum(row.load.cpu for row in usage.rows) == pytest.approx(usage.machine.cpu, abs=0.01)
    assert usage.memory.ram_total == psutil.virtual_memory().total
    assert usage.machine.ram == pytest.approx(psutil.virtual_memory().used, rel=0.2)
    assert usage.machine.vram <= usage.memory.vram_total


def test_idle_time_and_processes_together_fill_all_cores() -> None:
    source = WindowsLoadSource()
    before, begin = source.snapshot(), time.perf_counter()
    time.sleep(2)
    after, end = source.snapshot(), time.perf_counter()
    assert (after.taken - before.taken) / 10_000_000 == pytest.approx(end - begin, abs=0.5)
    busy = sum(
        process.cpu_time - before.processes[pid].cpu_time
        for pid, process in after.processes.items()
        if pid in before.processes and before.processes[pid].started == process.started
    )
    span = (after.taken - before.taken) * after.cores
    assert after.idle_time > before.idle_time
    assert 0.6 < (after.idle_time - before.idle_time + busy) / span < 1.1


def test_a_snapshot_is_quick_and_knows_this_process() -> None:
    source = WindowsLoadSource()
    source.snapshot()
    begin = time.perf_counter()
    snapshot = source.snapshot()
    assert time.perf_counter() - begin < 0.5
    assert snapshot.processes[os.getpid()].parent_pid == os.getppid()


def test_the_cards_are_read_from_windows() -> None:
    # Diese Nachbildung hat jeder PC. Ohne Grafikkarte steht sie zweimal da, einmal als Bildschirm.
    software = [card for card in descriptions() if card.name == "Microsoft Basic Render Driver"]
    assert [card for card in software if card.flags & 2]


@pytest.mark.skipif("CI" in os.environ, reason="Dort gibt es keine echte Grafikkarte")
def test_the_counters_name_the_cards_like_the_list_of_cards() -> None:
    # Prüft nur, dass beide Listen dieselben Kennungen benutzen. Ob eine Karte doppelt zählt, zeigt
    # er nicht: Zwei gleiche echte Karten sehen hier genauso aus. Ohne Karte ist nichts zu prüfen.
    known = {card.luid for card in real_cards()}
    assert not known or known & GpuCounters().cards()


def test_the_office_measures_this_computer() -> None:
    usage = command_line.connected().usage.read().value
    assert usage.machine
    assert usage.machine.ram_total_mb > 1000
    assert usage.rows[-1].name == OTHERS
