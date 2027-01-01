"""Die Summe aller Zeilen ist die Last des Rechners, und jeder Prozess zählt genau einmal."""

from dataclasses import astuple

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.last.domain.processes import Gpu, Memory, Owner, Process, Snapshot
from officorama.last.domain.usage import MORE, OTHERS, WINDOWS, WSL, Load, Row, Usage, measure
from tests.unit.computer import MEMORY, MIB, process, snapshot

GAME, ART = Owner("spiel", "Spiel", ""), Owner("grafik", "Grafik", "")


def row(usage: Usage, name: str) -> Row:
    [found] = [row for row in usage.rows if row.name == name]
    return found


def programs(row: Row) -> dict[str, int]:
    return {program.name: program.count for program in row.programs}


def total(usage: Usage) -> Load:
    parts = zip(*(astuple(row.load) for row in usage.rows), strict=True)
    return Load(*(sum(part) for part in parts))


numbers = st.integers(0, 40)
names = st.sampled_from(["claude.exe", "conhost.exe", "vmmemWSL", "dwm.exe", "a", "b", "c", "d"])
engines = st.dictionaries(st.sampled_from(["3D", "Copy", "Compute_0"]), st.floats(0, 120))
processes = st.lists(
    st.builds(
        Process,
        pid=st.integers(1, 40),
        parent_pid=numbers,
        name=names,
        started=st.integers(0, 3),
        cpu_time=st.integers(0, 3000),
        ram=st.integers(0, 40 * MIB),
        session_hint=st.sampled_from([None, "spiel", "fremd"]),
    ),
    max_size=40,
    unique_by=lambda each: each.pid,
)
memories = st.builds(
    Memory,
    ram_used=st.integers(0, 300 * MIB),
    ram_total=st.integers(300 * MIB, 500 * MIB),
    vram_used=st.none() | st.integers(0, 100 * MIB),
    vram_total=st.sampled_from([0, 100 * MIB]),
)


def build(
    taken: int, idle: int, rows: list[Process], gpu: dict[int, Gpu], memory: Memory
) -> Snapshot:
    return snapshot(taken, *rows, idle=idle, gpu=gpu, memory=memory)


snapshots = st.builds(
    build,
    st.integers(0, 3000),
    st.integers(0, 3000),
    processes,
    st.dictionaries(numbers, st.builds(Gpu, engines, st.integers(0, 60 * MIB))),
    memories,
)


@given(st.lists(snapshots, min_size=2, max_size=4))
def test_all_rows_together_are_the_machine_whatever_windows_reports(taken: list[Snapshot]) -> None:
    usage = measure(taken, {1: GAME, 2: ART}, {})
    memory = taken[-1].memory
    assert astuple(total(usage)) == pytest.approx(astuple(usage.machine), abs=1e-3)
    assert max(usage.machine.cpu, usage.machine.gpu) <= 100
    assert usage.machine.ram <= memory.ram_total
    assert usage.machine.vram <= memory.vram_total
    loads = [program.load for each in usage.rows for program in each.programs]
    assert min(min(astuple(load)) for load in loads) >= 0


@given(st.lists(snapshots, min_size=2, max_size=4))
def test_every_process_counts_exactly_once(taken: list[Snapshot]) -> None:
    usage = measure(taken, {1: GAME, 2: ART}, {})
    counted = sum(program.count for each in usage.rows for program in each.programs)
    assert counted == len(taken[-1].processes)
    sessions = [each.owner.session for each in usage.rows if each.owner]
    assert len(set(sessions)) == len(sessions)


def test_programs_of_a_session_are_summed_up_by_name() -> None:
    before = snapshot(0, process(1, name="claude.exe"))
    after = snapshot(
        1000,
        process(1, name="claude.exe", cpu_time=100, ram=5),
        process(2, 1, 20, name="python.exe", cpu_time=200, ram=7),
        process(3, 1, 20, name="python.exe", cpu_time=100, ram=9),
        process(4, 1, 20, name="conhost.exe"),
        process(5, 1, 20, name="bash.exe"),
    )
    game = row(measure([before, after], {1: GAME}, {}), "Spiel")
    assert programs(game) == {"Python": 2, "Claude": 1, "Hilfsprogramme": 2}
    assert game.programs[0].load == Load(cpu=30.0, ram=16)
    assert game.load == Load(cpu=40.0, ram=21)


def test_a_session_has_a_row_even_when_it_does_nothing() -> None:
    quiet = snapshot(1000, process(1), idle=1000)
    usage = measure([snapshot(0, process(1)), quiet], {1: GAME}, {})
    assert [each.name for each in usage.rows] == ["Spiel", OTHERS]
    assert usage.machine == Load()


def test_a_session_open_in_two_terminals_has_one_row() -> None:
    elsewhere = Owner("spiel", "Spiel", "D:\\Anderswo")
    taken = snapshot(1000, process(1, ram=5), process(2, ram=7))
    usage = measure([snapshot(0), taken], {1: GAME, 2: elsewhere}, {})
    assert [each.name for each in usage.rows] == ["Spiel", OTHERS]
    assert row(usage, "Spiel").load.ram == 12


def test_wsl_has_its_own_row_and_never_belongs_to_a_session() -> None:
    wsl = process(2, 1, 20, name="vmmemWSL", ram=50, session_hint="spiel")
    usage = measure([snapshot(0), snapshot(1000, process(1), wsl)], {1: GAME}, {})
    assert [each.name for each in usage.rows] == ["Spiel", WSL, OTHERS]
    assert row(usage, WSL).load.ram == 50
    assert row(usage, "Spiel").load.ram == 0


def test_codex_belongs_to_the_session_that_started_it() -> None:
    """So startet `codex exec` unter Windows: über eine Shell und Node, ohne geerbte Kennung."""
    taken = snapshot(
        1000,
        process(1, name="claude.exe", ram=5),
        process(2, 1, 20, name="bash.exe"),
        process(3, 2, 30, name="node.exe", ram=3),
        process(4, 3, 40, name="codex.exe", cpu_time=100, ram=7),
        process(5, 4, 50, name="powershell.exe", ram=2),
    )
    usage = measure([snapshot(0, process(4, 3, 40)), taken], {1: GAME, 9: ART}, {})
    assert [each.name for each in usage.rows] == ["Spiel", "Grafik", OTHERS]
    game = row(usage, "Spiel")
    assert programs(game) == {"Codex": 1, "Claude": 1, "Node": 1, "Hilfsprogramme": 2}
    assert game.programs[0].load == Load(cpu=10.0, ram=7)
    assert game.load.ram == 17
    assert row(usage, "Grafik").programs == ()


def test_codex_still_belongs_to_the_session_after_its_shell_has_ended() -> None:
    taken = snapshot(1000, process(1), process(4, 3, 40, name="codex.exe", session_hint="spiel"))
    usage = measure([snapshot(0), taken], {1: GAME}, {})
    assert programs(row(usage, "Spiel"))["Codex"] == 1


def test_codex_without_a_session_is_one_of_the_others() -> None:
    """Im eigenen Terminal gestartet oder in VS Code."""
    taken = snapshot(
        1000,
        process(1, name="claude.exe"),
        process(2, name="code.exe"),
        process(3, 2, 20, name="codex.exe", ram=7),
    )
    usage = measure([snapshot(0), taken], {1: GAME}, {})
    assert [each.name for each in usage.rows] == ["Spiel", OTHERS]
    assert programs(row(usage, "Spiel")) == {"Claude": 1}
    assert programs(row(usage, OTHERS)) == {"Codex": 1, "code": 1, WINDOWS: 0}


def test_only_wsl_says_nothing_about_codex() -> None:
    wsl = process(2, name="vmmemWSL", ram=1900 * MIB)
    memory = Memory(ram_used=1900 * MIB, ram_total=4000 * MIB, vram_used=None, vram_total=0)
    usage = measure([snapshot(0), snapshot(1000, wsl, memory=memory)], {}, {})
    assert [each.name for each in usage.rows] == ["WSL", OTHERS]
    assert programs(row(usage, "WSL")) == {"vmmemWSL": 1}


def test_what_belongs_to_no_process_is_shown_as_windows() -> None:
    memory = Memory(ram_used=100, ram_total=1000, vram_used=30, vram_total=100)
    before = snapshot(0, process(1), process(9, cpu_time=0))
    # Prozess 9 ist beendet. Seine Rechenzeit fehlt in der Liste, aber nicht in der Summe.
    after = snapshot(1000, process(1, cpu_time=100, ram=40), idle=400, memory=memory)
    usage = measure([before, after], {1: GAME}, {})
    assert usage.machine == Load(cpu=60.0, ram=100, vram=30)
    [windows] = row(usage, OTHERS).programs
    assert (windows.name, windows.count) == (WINDOWS, 0)
    assert windows.load == Load(cpu=50.0, ram=60, vram=30)


def test_the_nonsense_of_dwm_shortens_the_others_and_not_the_session() -> None:
    memory = Memory(ram_used=0, ram_total=1000, vram_used=80, vram_total=100)
    gpu = {1: Gpu(memory=50), 2: Gpu(memory=9000)}
    taken = snapshot(1000, process(1), process(2, name="dwm.exe"), gpu=gpu, memory=memory)
    usage = measure([snapshot(0), taken], {1: GAME}, {})
    assert row(usage, "Spiel").load.vram == 50
    assert row(usage, OTHERS).load.vram == pytest.approx(30)
    assert usage.machine.vram == 80


def test_without_a_total_the_card_is_the_sum_but_never_more_than_it_has() -> None:
    def used(memory: int) -> float:
        taken = snapshot(1000, process(1), gpu={1: Gpu(memory=memory)})
        return measure([snapshot(0), taken], {1: GAME}, {}).machine.vram

    assert used(70 * MIB) == 70 * MIB
    assert used(7000 * MIB) == MEMORY.vram_total


def test_the_gpu_is_as_busy_as_its_busiest_engine_and_everybody_has_a_share() -> None:
    gpu = {1: Gpu({"3D": 30.0, "Copy": 10.0}), 2: Gpu({"3D": 20.0}), 3: Gpu({"Compute_0": 40.0})}
    after = snapshot(1000, process(1), process(2), process(3), gpu=gpu)
    usage = measure([snapshot(0), after], {1: GAME, 2: ART}, {})
    assert usage.machine.gpu == 50.0
    assert row(usage, "Spiel").load.gpu == pytest.approx(20)
    assert row(usage, "Grafik").load.gpu == pytest.approx(10)
    assert row(usage, OTHERS).load.gpu == pytest.approx(20)


def test_cpu_and_gpu_are_smoothed_over_all_snapshots() -> None:
    def at(taken: int, cpu_time: int, percent: float) -> Snapshot:
        busy = {1: Gpu({"3D": percent})}
        return snapshot(taken, process(1, cpu_time=cpu_time), idle=taken - cpu_time, gpu=busy)

    taken = [at(0, 0, 99.0), at(1000, 900, 90.0), at(2000, 900, 0.0), at(3000, 900, 0.0)]
    load = row(measure(taken, {1: GAME}, {}), "Spiel").load
    assert (load.cpu, load.gpu) == (pytest.approx(30), pytest.approx(30))


def test_reused_number_does_not_inherit_the_load_of_its_predecessor() -> None:
    old = process(1, started=5, cpu_time=900)
    new = process(1, started=6, cpu_time=100)
    busy = {1: Gpu({"3D": 60.0})}
    taken = [snapshot(0, old), snapshot(500, old, gpu=busy), snapshot(1000, new, idle=900)]
    usage = measure(taken, {1: GAME}, {})
    assert row(usage, "Spiel").load == Load(cpu=10.0)
    assert usage.machine.gpu == row(usage, OTHERS).load.gpu == 30.0


def test_no_time_between_snapshots_means_no_load() -> None:
    same = snapshot(5, process(1, cpu_time=900))
    assert measure([same, same], {1: GAME}, {}).machine.cpu == 0.0


def test_of_the_others_only_the_heaviest_programs_have_a_name() -> None:
    many = [process(pid, ram=pid, name=f"p{pid}.exe") for pid in range(1, 13)]
    memory = Memory(ram_used=78, ram_total=1000, vram_used=None, vram_total=0)
    usage = measure([snapshot(0), snapshot(1000, *many, memory=memory)], {}, {})
    others = row(usage, OTHERS)
    assert [each.name for each in others.programs][-3:] == ["p5", MORE, WINDOWS]
    assert programs(others)[MORE] == 4
    assert others.load.ram == 78


def test_whoever_fills_the_ram_is_named_even_without_any_cpu() -> None:
    gib = 1024 * MIB
    memory = Memory(ram_used=30 * gib, ram_total=64 * gib, vram_used=None, vram_total=0)
    busy = [process(pid, name=f"p{pid}.exe", cpu_time=1) for pid in range(1, 9)]
    full = process(9, name="Speicherfresser.exe", ram=20 * gib)
    usage = measure([snapshot(0), snapshot(1000, *busy, full, memory=memory)], {}, {})
    assert row(usage, OTHERS).programs[0].name == "Speicherfresser"
