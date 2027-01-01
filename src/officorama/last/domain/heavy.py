"""Was von den Programmen läuft, von denen nur ein paar zugleich laufen sollen."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from officorama.last.domain.processes import Owner, Process, ancestors, owner_of
from officorama.last.domain.programs import GODOT, program, takes_godot_place


@dataclass(frozen=True, slots=True)
class HeavyRun:
    program: str
    started: int
    """FILETIME, wie bei `Process`."""
    owner: Owner | None


def heavy_runs(
    processes: Mapping[int, Process],
    limited: Collection[str],
    roots: Mapping[int, Owner],
    known: Mapping[str, Owner],
) -> tuple[HeavyRun, ...]:
    names = {name.casefold(): name for name in limited}
    return tuple(
        HeavyRun(names[label], process.started, owner_of(process, processes, roots, known))
        for process in processes.values()
        if (label := program(process.name).casefold()) in names and _counts(process, processes)
    )


def _counts(process: Process, processes: Mapping[int, Process]) -> bool:
    """Viele Programme bestehen aus mehreren Prozessen: Dann zählt nur der erste. Ein Godot, das ein
    Godot startet, sind dagegen zwei."""
    label = program(process.name)
    if label == GODOT:
        return takes_godot_place(process.name)
    return all(program(each.name) != label for each in ancestors(process, processes))
