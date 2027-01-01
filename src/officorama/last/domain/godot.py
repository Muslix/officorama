"""Die zwei Godot-Plätze: wer sitzt, und ob jemand ansteht (docs/spec.md, Abschnitt 3.6)."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum

from officorama.last.domain.processes import Owner

PLACES = 2


@dataclass(frozen=True, slots=True, order=True)
class GodotRun:
    """Ein laufendes Godot. Geordnet nach dem Start."""

    started: int
    pid: int


class Queue(StrEnum):
    """Worauf jemand wartet. Wer es ist, verraten die Ordner der Sperre nicht."""

    ONE = "ein_platz"
    BOTH = "beide_plaetze"


@dataclass(frozen=True, slots=True)
class Godot:
    running: tuple[tuple[GodotRun, Owner | None], ...] = ()
    """Das älteste zuerst."""
    queue: Queue | None = None


def queue(gate: bool, both: bool, running: int) -> Queue | None:
    """Ein Ordner allein genügt nicht: Nach einem Absturz bleibt er liegen.

    Ist genug frei, wartet niemand.
    """
    if both and running > 0:
        return Queue.BOTH
    if gate and running >= PLACES:
        return Queue.ONE
    return None


def seated(
    before: Sequence[GodotRun | None], running: Collection[GodotRun]
) -> tuple[GodotRun | None, ...]:
    """Wer sitzt, bleibt sitzen, auch wenn der andere Platz frei wird. Neue füllen die Lücken."""
    seats = [run if run in running else None for run in before]
    for run in sorted(running):
        if run not in seats and None in seats:
            seats[seats.index(None)] = run
    return tuple(seats)
