"""Wer an welchem Testrechner sitzt (docs/spec.md, Abschnitt 3.6)."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from officorama.last.domain.processes import Owner

PLACES = 2
"""So viele Testrechner stehen im Raum, solange der Nutzer nichts anderes wählt."""


@dataclass(frozen=True, slots=True, order=True)
class GodotRun:
    """Ein laufendes Godot. Geordnet nach dem Start."""

    started: int
    pid: int


@dataclass(frozen=True, slots=True)
class Godot:
    running: tuple[tuple[GodotRun, Owner | None], ...] = ()
    """Das älteste zuerst."""


def seated(
    before: Sequence[GodotRun | None], running: Collection[GodotRun]
) -> tuple[GodotRun | None, ...]:
    """Wer sitzt, bleibt sitzen, auch wenn der andere Platz frei wird. Neue füllen die Lücken."""
    seats = [run if run in running else None for run in before]
    for run in sorted(running):
        if run not in seats and None in seats:
            seats[seats.index(None)] = run
    return tuple(seats)
