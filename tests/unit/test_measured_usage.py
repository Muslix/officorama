"""Die Quelle „Last“: aus der Messung werden Zeilen, der Rechner und die Plätze je Büro."""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.adapters.measured_usage import MeasuredUsage
from officorama.buero.domain.offices import office_of
from officorama.buero.domain.readings import GodotPlaces, Office, Offices, Usage
from officorama.buero.domain.state import Readings, assemble
from officorama.codex.domain.runs import Run
from officorama.last.application.meter import Measurement, Meter
from officorama.last.domain.processes import Gpu, Memory, Snapshot
from tests.claude import filetime
from tests.unit.computer import (
    MIB,
    FakeComputer,
    FakeRegistry,
    no_wait,
    process,
    session,
    snapshot,
)
from tests.unit.offices import NOON, person

GODOT = "Godot_v4.6-stable_win64.exe"


def source(
    computer: FakeComputer, registry: FakeRegistry, offices: Offices = (), places: int = 2
) -> MeasuredUsage:
    def limited() -> set[str]:
        return {"Godot"}

    return MeasuredUsage(
        lambda: Meter(computer, registry, no_wait, limited), lambda: offices, lambda: places
    )


@pytest.fixture
def harbour(tmp_path: Path) -> Office:
    (tmp_path / "hafen" / "spiel").mkdir(parents=True)
    (tmp_path / "hafen" / "spiel" / "project.godot").touch()
    return Office("hafen", "Hafen", str(tmp_path / "hafen"))


@pytest.fixture
def club(tmp_path: Path) -> Office:
    (tmp_path / "verein").mkdir()
    return Office("verein", "Verein", str(tmp_path / "verein"))


def test_a_session_with_its_programs_becomes_a_row_with_whole_megabytes() -> None:
    memory = Memory(10 * MIB, 64 * MIB, 5 * MIB, 16 * MIB)
    after = snapshot(
        1000,
        process(1, name="claude.exe", cpu_time=300, ram=2 * MIB + 9),
        idle=500,
        gpu={1: Gpu({"3D": 40.0}, 3 * MIB)},
        memory=memory,
    )
    computer = FakeComputer(snapshot(0, process(1)), after)
    usage = source(computer, FakeRegistry(session("spiel", 1))).read().value
    [game, others] = usage.rows
    [claude] = game.load.programs
    assert (game.name, game.session, others.session) == ("Spiel", "spiel", None)
    assert (claude.name, claude.count, claude.cpu, claude.ram_mb, claude.gpu) == (
        "Claude", 1, 30.0, 2, 40.0,
    )  # fmt: skip
    assert claude.vram_mb == 3
    assert usage.machine
    assert (usage.machine.cpu, usage.machine.gpu) == (50.0, 40.0)
    assert (usage.machine.ram_total_mb, usage.machine.vram_total_mb) == (64, 16)
    assert (usage.machine.vram_mb, game.load.vram_mb, others.load.vram_mb) == (5, 3, 2)


@given(st.lists(st.integers(0, 9 * MIB), min_size=3, max_size=9), st.integers(0, 99 * MIB))
def test_offices_and_other_loads_together_are_the_machine_to_the_megabyte(
    ram: list[int], used: int
) -> None:
    processes = [process(pid, ram=size) for pid, size in enumerate(ram, 1)]
    taken = snapshot(1000, *processes, memory=Memory(used, 99 * MIB, None, 0))
    registry = FakeRegistry(session("a", 1), session("b", 2), session("fremd", 3))
    offices = (Office("hafen", "Hafen", "X:\\fehlt", found=False),)
    usage = source(FakeComputer(taken), registry, offices).read().value
    people = (person("a"), person("b"))
    state = assemble(NOON, Readings(offices=offices, people=people, usage=usage), ())
    [office] = state.offices
    assert state.machine
    assert office.load
    assert [row.name for row in state.other_loads] == ["Fremd", "Übriges"]
    others = sum(row.load.ram_mb for row in state.other_loads)
    assert office.load.ram_mb + others == state.machine.ram_mb <= state.machine.ram_total_mb


def test_after_clear_and_resume_the_office_still_has_the_whole_load() -> None:
    offices = (Office("hafen", "Hafen", "D:\\Hafen", found=False),)
    orphan = process(5, 99, 20, name=GODOT, ram=7 * MIB, session_hint="a")
    memory = Memory(20 * MIB, 64 * MIB, None, 0)
    before = snapshot(0, process(1, ram=4 * MIB), orphan, memory=memory)
    after = snapshot(0, process(2, ram=5 * MIB), orphan, memory=memory)
    computer, registry = FakeComputer(before), FakeRegistry(session("a", 1))
    usage = source(computer, registry, offices)
    usage.read()
    registry.entries = [session("b", 1)]
    usage.read()
    computer.snapshots, registry.entries = [after], [session("b", 2)]
    readings = Readings(offices=offices, people=(person("b"),), usage=usage.read().value)
    state = assemble(NOON, readings, ())
    assert state.offices[0].load
    assert state.offices[0].load.ram_mb == 12
    assert [(row.name, row.load.ram_mb) for row in state.other_loads] == [("Übriges", 8)]


def with_godots(*godots: tuple[int, int]) -> Snapshot:
    """Je Godot seine Nummer und die Sitzung, der es gehört."""
    running = [process(pid, parent, pid, name=GODOT) for pid, parent in godots]
    return snapshot(0, process(1), process(2), process(3), *running)


def test_every_office_with_godot_has_its_own_places(harbour: Office, club: Office) -> None:
    registry = FakeRegistry(
        session("spiel", 1, folder=harbour.folder + "/.claude/worktrees/kran"),
        session("seite", 2, folder=club.folder),
        session("fremd", 3, folder="X:/anderswo"),
    )
    computer = FakeComputer(with_godots((20, 1), (21, 2), (22, 3), (23, 99)))
    usage = source(computer, registry, (harbour, club)).read().value
    assert usage.godot == {"hafen": GodotPlaces(("spiel", None))}


def test_what_runs_of_limited_programs_is_counted_with_its_session(harbour: Office) -> None:
    computer = FakeComputer(with_godots((20, 1), (21, 99)))
    usage = source(computer, FakeRegistry(session("spiel", 1)), (harbour,)).read().value
    assert [(run.program, run.session) for run in usage.heavy] == [
        ("Godot", "spiel"),
        ("Godot", ""),
    ]


def test_the_room_has_no_more_places_than_the_user_wants(harbour: Office) -> None:
    registry = FakeRegistry(session("spiel", 1, folder=harbour.folder))
    for places in (1, 2, 4):
        usage = source(FakeComputer(with_godots((20, 1))), registry, (harbour,), places)
        assert usage.read().value.godot["hafen"].seats == ("spiel", None)[:places]


def test_a_session_stays_at_its_place_when_the_other_one_leaves(harbour: Office) -> None:
    registry = FakeRegistry(*(session(name, pid, folder=harbour.folder) for pid, name in
                              enumerate(("spiel", "tester", "grafik"), 1)))  # fmt: skip
    computer = FakeComputer(
        snapshot(0),
        with_godots((20, 1), (21, 2)),
        with_godots((21, 2)),
        with_godots((21, 2), (22, 3)),
    )
    usage = source(computer, registry, (harbour,))
    seats = [usage.read().value.godot["hafen"].seats for _ in range(3)]
    assert seats == [("spiel", "tester"), (None, "tester"), ("grafik", "tester")]


def test_whoever_uses_blender_has_a_place_to_render(
    harbour: Office, club: Office, tmp_path: Path
) -> None:
    gone = Office("weg", "Weg", str(tmp_path / "weg"), found=False)
    registry = FakeRegistry(session("spiel", 1, folder=harbour.folder), session("fremd", 2))
    resting = snapshot(0, process(1), process(2))
    rendering = snapshot(
        0,
        process(1),
        process(2),
        process(20, 1, name="blender.exe"),
        process(21, 2, name="blender.exe"),
    )
    computer = FakeComputer(resting, resting, resting, rendering, resting)
    usage = source(computer, registry, (harbour, club, gone))
    assert usage.read().value.blender == set()
    # Ein Bild, das später dazukommt, sieht das Büro erst nach dem nächsten Start.
    (tmp_path / "verein" / "bilder").mkdir()
    (tmp_path / "verein" / "bilder" / "boot.blend").touch()
    assert usage.read().value.blender == set()
    assert [usage.read().value.blender for _ in range(2)] == [{"hafen"}, {"hafen"}]
    again = source(FakeComputer(resting), registry, (harbour, club, gone))
    assert again.read().value.blender == {"verein"}


def test_a_missing_folder_has_no_places(harbour: Office) -> None:
    gone = Office(harbour.id, harbour.name, harbour.folder, found=False)
    assert source(FakeComputer(with_godots()), FakeRegistry(), (gone,)).read().value.godot == {}


def test_a_failed_start_is_tried_again() -> None:
    attempts: list[int] = []

    def open_meter() -> Meter:
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("noch nicht bereit")
        return Meter(FakeComputer(snapshot(0)), FakeRegistry(), no_wait)

    usage = MeasuredUsage(open_meter, lambda: ())
    with pytest.raises(OSError, match="noch nicht bereit"):
        usage.read()
    assert usage.read().value.machine
    usage.read()
    assert len(attempts) == 2


def test_the_warnings_know_the_last_load_until_there_is_a_new_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sie sehen aus einem anderen Thread nach, auch während gerade gemessen wird."""
    usage = source(FakeComputer(snapshot(0)), FakeRegistry())
    assert usage.latest() is None
    first = usage.read().value
    seen: list[Usage | None] = []
    measure = Meter.measure

    def watched(meter: Meter) -> Measurement:
        seen.append(usage.latest())
        if len(seen) == 2:
            raise OSError("antwortet nicht")
        return measure(meter)

    monkeypatch.setattr(Meter, "measure", watched)
    second = usage.read().value
    with pytest.raises(OSError, match="antwortet nicht"):
        usage.read()
    assert (seen[0], seen[1]) == (first, second)
    assert usage.latest() is None


@pytest.mark.parametrize(
    ("folder", "expected"),
    [
        ("E:\\Projekte\\Hafen", "hafen"),
        ("e:\\projekte\\hafen\\", "hafen"),
        ("E:\\Projekte\\Hafen\\.claude\\worktrees\\kran", "hafen"),
        ("E:\\Projekte\\Hafen\\Werkzeuge\\Karte", "werkzeuge"),
        ("E:\\Projekte\\Hafen 2", None),
        ("D:\\Projekte\\Hafen", None),
        ("", None),
    ],
)
def test_a_folder_belongs_to_the_closest_office_above_it(folder: str, expected: str | None) -> None:
    offices = (
        Office("hafen", "Hafen", "E:\\Projekte\\Hafen"),
        Office("werkzeuge", "Werkzeuge", "E:\\Projekte\\Hafen\\Werkzeuge"),
    )
    found = office_of(folder, offices)
    assert (found.id if found else None) == expected


def test_the_helpers_learn_which_codex_runs_until_measuring_fails() -> None:
    began = filetime(NOON)
    codex = (process(2, 1, began, name="codex.exe"), process(3, 0, began, name="codex.exe"))
    computer = FakeComputer(snapshot(0, process(1), *codex))
    usage = source(computer, FakeRegistry(session("spiel", 1)))
    assert usage.codex_runs() is None
    usage.read()
    assert usage.codex_runs() == (Run(2, NOON, "spiel"), Run(3, NOON, None))
    computer.snapshots = [snapshot(1, process(1))]
    usage.read()
    assert usage.codex_runs() == ()
    computer.snapshots = []
    with pytest.raises(IndexError):
        usage.read()
    assert usage.codex_runs() is None
