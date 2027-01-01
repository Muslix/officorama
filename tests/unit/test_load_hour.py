"""Die Last der letzten Stunde: was hineinkommt, was herausfällt, und dass die Summe stimmt."""

from datetime import datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.domain.load_hour import KEPT, STEP, LoadHour, Moment, shared
from officorama.buero.domain.readings import Load, Machine, NamedLoad, Office, Program, Usage
from tests.unit.offices import NOON, person


def row(name: str, cpu: float, ram: int = 0, session: str | None = None) -> NamedLoad:
    return NamedLoad(name, Load(cpu, ram, cpu, ram), session)


def usage(*rows: NamedLoad) -> Usage:
    loads = [each.load for each in rows]
    cpu, gpu = sum(load.cpu for load in loads), sum(load.gpu for load in loads)
    ram, vram = sum(load.ram_mb for load in loads), sum(load.vram_mb for load in loads)
    return Usage(Machine(cpu, ram, 32000, gpu, vram, 12000), rows)


def seconds(count: float) -> datetime:
    return NOON + timedelta(seconds=count)


def hour(*measured: tuple[float, Usage]) -> LoadHour:
    kept = LoadHour()
    for at, each in measured:
        kept.add(seconds(at), each)
    return kept


def loads(moment: Moment) -> dict[str, float]:
    return {each.name: each.load.cpu for each in moment.rows}


def test_fifteen_seconds_become_one_mean() -> None:
    kept = hour((0, usage(row("a", 10))), (14.9, usage(row("a", 30))), (15, usage(row("a", 50))))
    first, second = kept.until(seconds(15))
    assert (first.at, loads(first), first.machine.cpu) == (NOON, {"a": 20}, 20)
    assert (second.at, loads(second)) == (NOON + STEP, {"a": 50})


def test_whoever_was_there_for_half_of_the_time_counts_half() -> None:
    game = NamedLoad(
        "Spiel",
        Load(8, 300, 4, 100, (Program("Godot", 2, 8, 300, 4, 100),)),
        "s1",
    )
    [moment] = hour((0, usage(row("Übriges", 2))), (2, usage(game, row("Übriges", 2)))).until(NOON)
    found = {each.name: each for each in moment.rows}
    assert found["Spiel"].load == Load(4, 150, 2, 50, (Program("Godot", 2, 4, 150, 2, 50),))
    assert found["Spiel"].session == "s1"
    assert found["Übriges"].load.cpu == 2
    assert moment.machine == Load(6, 150, 4, 50)


def test_a_session_keeps_its_row_when_its_name_changes() -> None:
    [moment] = hour(
        (0, usage(row("Neu", 4, session="s1"))), (2, usage(row("Spiel", 6, session="s1")))
    ).until(NOON)
    assert loads(moment) == {"Spiel": 5}


@given(
    st.lists(
        st.lists(st.tuples(st.sampled_from("abc"), st.floats(0, 30), st.integers(0, 9000))),
        min_size=1,
        max_size=7,
    )
)
def test_every_mean_still_adds_up_to_the_machine(
    samples: list[list[tuple[str, float, int]]],
) -> None:
    measured = [
        (2.0 * number, usage(*(row(name, cpu, ram, name) for name, cpu, ram in sample)))
        for number, sample in enumerate(samples)
    ]
    [moment] = hour(*measured).until(seconds(14))
    assert sum(loads(moment).values()) == pytest.approx(moment.machine.cpu)
    assert sum(each.load.ram_mb for each in moment.rows) == moment.machine.ram_mb
    assert sum(each.load.vram_mb for each in moment.rows) == moment.machine.vram_mb


def test_after_an_hour_the_oldest_moment_goes() -> None:
    kept = LoadHour()
    for second in range(0, 2 * 3600, 5):
        kept.add(seconds(second), usage(row("a", 1)))
    now = seconds(2 * 3600 - 5)
    moments = kept.until(now)
    # Der älteste beginnt vor der Stunde und reicht hinein.
    assert now - KEPT - STEP < moments[0].at <= now - KEPT
    assert (len(moments), moments[-1].at) == (KEPT // STEP + 1, seconds(2 * 3600 - 15))
    # Auch wenn lange nichts mehr gemessen wurde.
    assert kept.until(now + KEPT + STEP) == ()


def test_without_a_measurement_there_is_a_gap_and_no_zero() -> None:
    kept = hour((0, usage(row("a", 1))), (20, Usage()), (300, usage(row("a", 1))))
    assert [each.at for each in kept.until(seconds(300))] == [NOON, seconds(300)]
    assert LoadHour().until(NOON) == ()


def test_the_same_instant_counts_once() -> None:
    """So ist es in der angehaltenen Vorführung, dort aber stundenlang."""
    kept = hour((0, usage(row("a", 10))), *[(2, usage(row("a", 30)))] * 50)
    assert loads(kept.until(NOON)[0]) == {"a": 20}


def test_when_the_clock_is_set_back_the_new_time_counts() -> None:
    kept = hour(*((second, usage(row("a", second))) for second in (0, 60, 120, 180, 65)))
    assert [(each.at, loads(each)["a"]) for each in kept.until(seconds(65))] == [
        (NOON, 0),
        (seconds(60), 65),
    ]


def test_everything_belongs_to_the_people_of_now_also_after_a_clear() -> None:
    offices = (Office("hafen", "Hafen", "D:\\Hafen"),)
    people = (person("p1", sessions=("alt", "neu")), person("p2", "geschlossen", sessions=("x",)))
    kept = hour(
        (0, usage(row("Spiel", 3, session="alt"), row("Verein", 2, session="x"))),
        (15, usage(row("Spiel", 1, session="alt"), row("Spiel", 4, session="neu"))),
        (30, usage(row("Übriges", 7))),
    )
    before, after, last = shared(kept.until(seconds(30)), offices, people)
    assert {key: load.cpu for key, load in before.people.items()} == {"p1": 3}
    assert [each.session for each in before.others] == ["x"]
    assert {key: load.cpu for key, load in after.people.items()} == {"p1": 5}
    assert (last.at, last.machine.cpu, dict(last.people)) == (seconds(30), 7, {})
    assert [each.name for each in last.others] == ["Übriges"]
