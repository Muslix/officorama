from officorama.last.domain.processes import Owner, Process, owner_of
from tests.unit.computer import process

GAME, ART = Owner("spiel", "Spiel", ""), Owner("grafik", "Grafik", "")


def table(*processes: Process) -> dict[int, Process]:
    return {item.pid: item for item in processes}


def test_child_and_grandchild_belong_to_the_session() -> None:
    claude, bash, godot = process(1), process(2, 1, 20), process(3, 2, 30)
    assert owner_of(godot, table(claude, bash, godot), {1: GAME}, {}) == GAME


def test_a_session_started_by_another_one_counts_for_itself() -> None:
    outer, inner, godot = process(1), process(2, 1, 20), process(3, 2, 30)
    assert owner_of(godot, table(outer, inner, godot), {1: GAME, 2: ART}, {}) == ART


def test_lost_parent_falls_back_to_the_inherited_variable() -> None:
    godot = process(3, parent=99, session_hint="spiel")
    assert owner_of(godot, table(process(1), godot), {1: ART}, {"spiel": GAME}) == GAME


def test_tree_wins_over_an_outdated_variable() -> None:
    claude, bash = process(1), process(2, 1, 20, session_hint="grafik")
    assert owner_of(bash, table(claude, bash), {1: GAME}, {"grafik": ART}) == GAME


def test_a_variable_nobody_knows_still_names_a_session() -> None:
    godot = process(3, session_hint="0a1b2c3d-4e5f")
    owner = owner_of(godot, table(godot), {}, {})
    assert owner == Owner("0a1b2c3d-4e5f", "Unbekannte Session 0a1b2c3d", "")
    empty = process(4, session_hint="")
    assert owner_of(empty, table(empty), {}, {}) is None


def test_reused_number_is_no_parent() -> None:
    young_stranger, old_child = process(1, started=50), process(2, 1, started=20)
    assert owner_of(old_child, table(young_stranger, old_child), {1: GAME}, {}) is None


def test_a_circle_of_parents_ends() -> None:
    a, b = process(1, 2), process(2, 1)
    assert owner_of(a, table(a, b), {}, {}) is None
