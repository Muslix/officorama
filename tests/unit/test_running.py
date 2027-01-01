"""Welche Einträge der Sitzungsliste gehören zu einer Sitzung, die lebt?"""

from datetime import UTC, datetime

import pytest

from officorama.shared.language import sentence
from officorama.sitzungen.application.running import Running, RunningSessions
from tests.claude import filetime
from tests.unit.computer import FakeRegistry, session

NOON = datetime(2026, 12, 28, 12, tzinfo=UTC)
UNCLEAR = sentence("source.sessions_not_understood")
MISSING = sentence("source.sessions_missing")
MINUTE = 60 * 10_000_000


class FakeProcesses:
    def __init__(self, **processes: int) -> None:
        self.living = {int(pid.removeprefix("p")): start for pid, start in processes.items()}

    def started(self, pid: int) -> int | None:
        return self.living.get(pid)


def test_an_entry_of_an_ended_session_never_shows_up() -> None:
    registry = FakeRegistry(session("spiel", 1, 10), session("liegengeblieben", 2, 10))
    assert [
        each.id for each in RunningSessions(registry, FakeProcesses(p1=10)).read().sessions
    ] == ["spiel"]


def test_a_number_given_to_another_process_is_not_the_session() -> None:
    registry = FakeRegistry(session("alt", 1, 10))
    processes = FakeProcesses(p1=11)
    running = RunningSessions(registry, processes)
    assert running.read() == Running()
    processes.living[1] = 10
    assert [each.id for each in running.read().sessions] == ["alt"]
    processes.living[1] = 12  # beendet, und Windows vergibt die Nummer gleich wieder
    assert running.read() == Running()


def test_without_a_start_in_the_entry_a_later_process_is_a_stranger() -> None:
    noon = filetime(NOON)
    entry = session("spiel", 1, None, updated_ms=int(NOON.timestamp() * 1000))
    [found] = RunningSessions(FakeRegistry(entry), FakeProcesses(p1=noon - MINUTE)).read().sessions
    assert found.started == noon - MINUTE
    later = FakeProcesses(p1=noon + MINUTE)
    assert RunningSessions(FakeRegistry(entry), later).read() == Running()


def test_nobody_leaves_while_the_entry_is_being_written() -> None:
    registry, processes = FakeRegistry(session("spiel", 1, 10)), FakeProcesses(p1=10)
    running = RunningSessions(registry, processes)
    before = running.read()
    registry.entries, registry.garbled = [], {1: NOON}
    registry.trouble = UNCLEAR
    # Wir kennen sie schon, also fehlt niemand.
    assert running.read() == Running(before.sessions, registry.trouble, complete=True)
    del processes.living[1]
    assert running.read().sessions == ()


@pytest.mark.parametrize("changed", [NOON, None])
def test_an_entry_nobody_understands_may_be_a_session(changed: datetime | None) -> None:
    """Auch wenn die Liste sonst zu lesen ist, etwa nach einem Update von Claude Code."""
    registry = FakeRegistry(session("spiel", 1, 10))
    registry.garbled = {2: changed}
    processes = FakeProcesses(p1=10, p2=filetime(NOON) - MINUTE)
    running = RunningSessions(registry, processes)
    assert ([each.id for each in running.read().sessions], running.read().complete) == (
        ["spiel"], False,
    )  # fmt: skip
    del processes.living[2]
    assert running.read().complete


def test_after_a_crash_of_the_pc_its_broken_entries_mean_nobody() -> None:
    registry = FakeRegistry()
    registry.trouble, registry.garbled = UNCLEAR, {1: NOON, 2: NOON}
    # Die Nummer hat jetzt ein Programm, das erst nach dem letzten Schreiben begann.
    running = RunningSessions(registry, FakeProcesses(p2=filetime(NOON) + MINUTE))
    assert running.read() == Running((), registry.trouble, complete=True)


def test_without_a_list_anybody_may_be_running() -> None:
    registry = FakeRegistry()
    registry.trouble = MISSING
    found = RunningSessions(registry, FakeProcesses()).read()
    assert found == Running((), MISSING, complete=False)
