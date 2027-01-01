"""Welche Programme so schwer sind, dass sich eine Grenze lohnt."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from officorama.buero.domain.readings import Machine, NamedLoad
from officorama.last.domain.programs import BLENDER, CLAUDE, CODEX, GODOT, HELPERS, NAMELESS
from officorama.plaetze.domain.limits import most_of

HEAVY = 1000
"""Ab so viel MB Arbeits- oder Kartenspeicher je Programm."""
ROOM = 0.8
"""So viel vom Speicher des PCs sollen alle zusammen höchstens brauchen."""
MOST_PROPOSED = 4
_NEVER = {CLAUDE, CODEX, HELPERS, NAMELESS, "Node", "Python", "Git"}
"""Die laufen aus so vielen Gründen, dass eine Grenze das Falsche träfe."""


@dataclass(frozen=True, slots=True)
class Weight:
    """Was eines davon höchstens brauchte."""

    ram_mb: int = 0
    vram_mb: int = 0


def heavier(before: Mapping[str, Weight], rows: Iterable[NamedLoad]) -> dict[str, Weight]:
    """`before` mit dem, was gerade läuft. Von Fremdem zählt nur, was jeder als schwer kennt."""
    found = dict(before)
    for row in rows:
        for program in row.load.programs:
            if program.name in _NEVER or not (row.session or program.name in (GODOT, BLENDER)):
                continue
            count = max(program.count, 1)
            ram, vram = program.ram_mb // count, program.vram_mb // count
            if max(ram, vram) >= HEAVY:
                known = found.get(program.name, Weight())
                found[program.name] = Weight(max(ram, known.ram_mb), max(vram, known.vram_mb))
    return found


def proposed(
    weights: Mapping[str, Weight], limits: Mapping[str, int], machine: Machine | None
) -> dict[str, int]:
    """Je Programm ohne Grenze, wie viele zugleich in den PC passen."""
    if machine is None:
        return {}
    return {
        name: _fitting(weight, machine)
        for name, weight in weights.items()
        if most_of(limits, name) is None
    }


def _fitting(weight: Weight, machine: Machine) -> int:
    needs = (
        (weight.ram_mb, machine.ram_total_mb),
        # Ohne eigene Karte nennt Windows keinen Kartenspeicher.
        (weight.vram_mb if machine.vram_total_mb else 0, machine.vram_total_mb),
    )
    fits = [int(total * ROOM / each) for each, total in needs if each]
    return max(1, min(MOST_PROPOSED, *fits))
