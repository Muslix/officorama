from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from officorama.last.adapters.godot_lock import GodotLockFolder

from officorama.last.domain.godot import GodotRun, Queue, queue, seated

A, B, C = GodotRun(1, 11), GodotRun(2, 12), GodotRun(3, 13)


def test_whoever_sits_stays_when_the_other_place_becomes_free() -> None:
    seats = seated((None, None), {B, A})
    assert seats == (A, B)
    assert seated(seats, {B}) == (None, B)
    assert seated((None, B), {B, C}) == (C, B)


def test_a_third_godot_gets_a_place_as_soon_as_one_is_free() -> None:
    assert seated((A, B), {A, B, C}) == (A, B)
    assert seated((A, B), {A, C}) == (A, C)


@given(st.lists(st.sets(st.sampled_from([A, B, C])), max_size=8))
def test_nobody_sits_twice_and_no_place_stays_empty_while_a_godot_runs(
    moments: list[set[GodotRun]],
) -> None:
    seats: tuple[GodotRun | None, ...] = (None, None)
    for running in moments:
        seats = seated(seats, running)
        taken = [run for run in seats if run]
        assert len(seats) == 2
        assert len(set(taken)) == len(taken) == min(2, len(running))
        assert set(taken) <= running


@pytest.mark.parametrize(
    ("folders", "running", "expected"),
    [
        ([], 2, None),
        (["tor"], 2, Queue.ONE),
        (["tor"], 1, None),
        (["beide"], 1, Queue.BOTH),
        (["beide"], 0, None),
        (["tor", "beide"], 2, Queue.BOTH),
    ],
)
def test_somebody_queues_only_while_a_place_is_missing(
    folders: list[str], running: int, expected: Queue | None, tmp_path: Path
) -> None:
    for folder in folders:
        (tmp_path / folder).mkdir()
    lock = GodotLockFolder(tmp_path)
    assert queue(lock.gate(), lock.both(), running) is expected


def test_without_the_lock_nobody_queues(tmp_path: Path) -> None:
    lock = GodotLockFolder(tmp_path / "fehlt")
    assert (lock.gate(), lock.both()) == (False, False)
