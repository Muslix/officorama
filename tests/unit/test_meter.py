"""Der Messer über mehrere Runden: Sitzungen kommen, wechseln ihre Kennung und gehen."""

from hypothesis import given
from hypothesis import strategies as st

from officorama.last.application.meter import Measurement, Meter
from officorama.last.domain.godot import GodotRun
from officorama.last.domain.usage import OTHERS
from tests.unit.computer import (
    FakeComputer,
    FakeRegistry,
    no_wait,
    process,
    session,
    snapshot,
)

GODOT = "Godot_v4.6-stable_win64.exe"


def meter(computer: FakeComputer, registry: FakeRegistry | None = None) -> Meter:
    return Meter(computer, registry or FakeRegistry(), no_wait, lambda: {"godot", "Blender"})


def names(measurement: Measurement) -> list[str]:
    return [row.name for row in measurement.usage.rows]


def test_the_first_reading_already_knows_the_cpu() -> None:
    waited: list[float] = []
    computer = FakeComputer(
        snapshot(0, process(1)), snapshot(1000, process(1, cpu_time=250), idle=750)
    )
    first = Meter(computer, FakeRegistry(session("spiel", 1)), waited.append)
    [game, _] = first.measure().usage.rows
    assert game.load.cpu == 25.0
    assert waited == [1.0]
    first.measure()
    assert waited == [1.0]


def test_a_peak_fades_after_three_readings() -> None:
    taken = [snapshot(0, process(1))]
    taken += [snapshot(step * 1000, process(1, cpu_time=900), idle=0) for step in range(1, 6)]
    measured = meter(FakeComputer(*taken), FakeRegistry(session("spiel", 1)))
    loads = [measured.measure().usage.rows[0].load.cpu for _ in range(5)]
    assert [round(load) for load in loads] == [90, 45, 30, 0, 0]


def test_only_living_sessions_have_a_row() -> None:
    computer = FakeComputer(snapshot(0, process(1), process(2, started=99), process(3)))
    registry = FakeRegistry(
        session("spiel", 1), session("nummer neu vergeben", 2), session("weg", 77),
        session("ohne startzeit", 3, None),
    )  # fmt: skip
    assert names(meter(computer, registry).measure()) == ["Spiel", "Ohne Startzeit", OTHERS]


def test_a_session_keeps_its_row_while_its_file_is_being_written() -> None:
    registry = FakeRegistry(session("spiel", 1))
    measured = meter(FakeComputer(snapshot(0, process(1))), registry)
    assert names(measured.measure()) == ["Spiel", OTHERS]
    registry.entries = []
    assert names(measured.measure()) == ["Spiel", OTHERS]


def test_after_clear_an_orphan_with_the_old_variable_still_belongs_to_the_session() -> None:
    orphan = process(5, 99, 20, ram=7, session_hint="spiel")
    registry = FakeRegistry(session("spiel", 1))
    measured = meter(FakeComputer(snapshot(0, process(1), orphan)), registry)
    measured.measure()
    registry.entries = [session("spiel-neu", 1, name="Spiel")]
    [game, _] = measured.measure().usage.rows
    assert game.owner
    assert (game.owner.session, game.load.ram) == ("spiel-neu", 7)


def test_what_a_session_leaves_behind_keeps_its_name_until_it_ends() -> None:
    orphan = process(5, 99, 20, session_hint="spiel")
    computer = FakeComputer(
        snapshot(0, process(1), orphan),
        snapshot(1, process(1), orphan),
        snapshot(2, orphan),
        snapshot(3),
    )
    measured = meter(computer, FakeRegistry(session("spiel", 1)))
    rounds = [names(measured.measure()) for _ in range(3)]
    assert rounds == [["Spiel", OTHERS], ["Spiel (beendet)", OTHERS], [OTHERS]]


def test_a_codex_belongs_to_whoever_started_it_and_its_own_programs_are_no_second_one() -> None:
    computer = FakeComputer(
        snapshot(
            0,
            process(1),
            process(2, 1, name="node.exe"),
            process(3, 2, 20, name="codex.exe"),
            process(4, 3, name="bash.exe", started=21),
            process(5, 4, name="codex-command-runner.exe", started=22),
            process(6, 99, 30, name="codex.exe"),
            process(7, 99, 40, name="codex.exe", session_hint="spiel"),
        )
    )
    runs = meter(computer, FakeRegistry(session("spiel", 1))).measure().codex
    assert [(run.pid, run.started, run.owner and run.owner.session) for run in runs] == [
        (3, 20, "spiel"),
        (6, 30, None),
        (7, 40, "spiel"),
    ]


def test_an_orphan_follows_its_session_through_clear_and_resume_however_often() -> None:
    orphan = process(5, 99, 20, ram=7, session_hint="a")
    computer = FakeComputer(snapshot(0, process(1), orphan))
    registry = FakeRegistry(session("a", 1, name="Spiel"))
    measured = meter(computer, registry)
    measured.measure()
    # Zweimal nacheinander: `/clear`, Claude beenden und in einem neuen Prozess fortsetzen.
    for old, new, cleared in ((1, 2, "b"), (2, 3, "c")):
        registry.entries = [session(cleared, old, name="Spiel")]
        measured.measure()
        computer.snapshots = [snapshot(0, orphan)]
        assert names(measured.measure()) == ["Spiel (beendet)", OTHERS]
        computer.snapshots = [snapshot(0, process(new), orphan)]
        registry.entries = [session(cleared, new, name="Spiel")]
        [game, _] = measured.measure().usage.rows
        assert game.owner
        assert (game.name, game.owner.session, game.load.ram) == ("Spiel", cleared, 7)


@given(
    st.lists(
        st.dictionaries(st.integers(1, 3), st.sampled_from(["a", "b", "c"])), min_size=1, max_size=8
    )
)
def test_whatever_sessions_do_each_has_one_row_and_a_running_one_never_counts_as_ended(
    rounds: list[dict[int, str]],
) -> None:
    """Je Runde: welche Prozesse laufen und welche Sitzung in ihnen."""
    orphans = [process(90 + n, 99, ram=1, session_hint=hint) for n, hint in enumerate("abc")]
    computer, registry = FakeComputer(snapshot(0)), FakeRegistry()
    measured = meter(computer, registry)
    for running in rounds:
        computer.snapshots = [snapshot(0, *orphans, *(process(pid) for pid in running))]
        registry.entries = [session(identifier, pid) for pid, identifier in running.items()]
        rows = [row for row in measured.measure().usage.rows if row.owner]
        shown = [row.owner.session for row in rows if row.owner]
        ended = {row.owner.session for row in rows if row.owner and "(beendet)" in row.name}
        assert len(set(shown)) == len(shown)
        assert set(running.values()) <= set(shown)
        assert not ended & set(running.values())
        assert sum(row.load.ram for row in rows) == len(orphans)


def test_every_running_godot_is_named_with_its_session_the_oldest_first() -> None:
    computer = FakeComputer(
        snapshot(
            0,
            process(1),
            process(7, 99, 40, name=GODOT),
            process(8, 1, 30, name=GODOT),
            process(9, 1, 29, name="Godot_v4.6-stable_win64_console.exe"),
        )
    )
    measured = meter(computer, FakeRegistry(session("spiel", 1)))
    godot = measured.measure().godot
    assert [(run, owner and owner.session) for run, owner in godot.running] == [
        (GodotRun(30, 8), "spiel"),
        (GodotRun(40, 7), None),
    ]


def test_of_limited_programs_every_run_counts_once() -> None:
    """Blender startet sich für manches selbst noch einmal, ein Godot im Godot sind zwei."""
    computer = FakeComputer(
        snapshot(
            0,
            process(1),
            process(7, 1, 40, name="blender.exe"),
            process(8, 7, 41, name="blender.exe"),
            process(9, 1, 42, name=GODOT),
            process(10, 9, 43, name=GODOT),
            process(11, 99, 44, name="Blender.exe"),
            process(12, 1, 45, name="krita.exe"),
            process(13, 1, 46, name="Godot_v4.6-stable_win64_console.exe"),
        )
    )
    heavy = meter(computer, FakeRegistry(session("spiel", 1))).measure().heavy
    assert [(run.program, run.started, run.owner and run.owner.session) for run in heavy] == [
        ("Blender", 40, "spiel"),
        ("godot", 42, "spiel"),
        ("godot", 43, "spiel"),
        ("Blender", 44, None),
    ]
