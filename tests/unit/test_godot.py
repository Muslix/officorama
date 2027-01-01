from hypothesis import given
from hypothesis import strategies as st

from officorama.last.domain.godot import GodotRun, seated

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
