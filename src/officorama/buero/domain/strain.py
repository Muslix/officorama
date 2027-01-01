"""Ob dem PC die Luft ausgeht (docs/spec.md, Abschnitt 11): Prozessor, Arbeitsspeicher oder
Speicher der Grafikkarte sind eine Weile fast voll. Wie viele arbeiten, sagt darüber nichts: Sieben
leichte Sitzungen stören niemanden, zwei schwere schon."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.buero.domain.readings import Load, Machine, NamedLoad, Program, Usage
from officorama.last.domain.programs import HELPERS
from officorama.last.domain.usage import MORE, WINDOWS
from officorama.shared.language import Sentence, sentence

RELIEF = 20
"""Um so viele Prozentpunkte muss es nach einer Warnung besser werden, bis sie geht."""
GAP = timedelta(seconds=10)
"""Liegt zwischen zwei Messungen mehr, wissen wir nicht, was dazwischen war."""
FULL = 90
LASTS = 60
_NOT_ONE_PROGRAM = (MORE, WINDOWS, HELPERS)
"""Das ist keines, das der Nutzer beenden oder begrenzen könnte."""


class Part(StrEnum):
    CPU = "cpu"
    RAM = "ram"
    VRAM = "vram"


NAMES = {
    Part.CPU: sentence("alert.strain_cpu"),
    Part.RAM: sentence("alert.strain_ram"),
    Part.VRAM: sentence("alert.strain_vram"),
}
_OF: Mapping[Part, Callable[[Load | Program], float]] = {
    Part.CPU: lambda load: load.cpu,
    Part.RAM: lambda load: load.ram_mb,
    Part.VRAM: lambda load: load.vram_mb,
}


@dataclass(frozen=True, slots=True)
class Bounds:
    """Was der Nutzer dafür eingestellt hat."""

    full: int = FULL
    """Prozent."""
    lasts: timedelta = timedelta(seconds=LASTS)


@dataclass(frozen=True, slots=True)
class Strain:
    """Ein Teil des PCs ist voll."""

    since: datetime
    looked: datetime
    warns: bool = False


type Strains = Mapping[Part, Strain]


def levels(machine: Machine | None) -> dict[Part, float]:
    """In Prozent. Was sich nicht messen lässt, fehlt."""
    if machine is None:
        return {}
    found = {Part.CPU: machine.cpu}
    if machine.ram_total_mb:
        found[Part.RAM] = 100 * machine.ram_mb / machine.ram_total_mb
    if machine.vram_total_mb:
        found[Part.VRAM] = 100 * machine.vram_mb / machine.vram_total_mb
    return found


def strained(
    before: Strains, machine: Machine | None, bounds: Bounds, now: datetime
) -> dict[Part, Strain]:
    """Eine kurze Spitze zählt nicht: Fällt ein Teil vor der Warnung unter die Schwelle, beginnt er
    von vorn."""
    found: dict[Part, Strain] = {}
    for part, level in levels(machine).items():
        known = before.get(part)
        if known and now - known.looked > GAP:
            known = None
        if level >= bounds.full - (RELIEF if known and known.warns else 0):
            since = known.since if known else now
            warns = (known is not None and known.warns) or now - since >= bounds.lasts
            found[part] = Strain(since, now, warns)
    return found


def text_of(parts: tuple[Part, ...], usage: Usage, owners: Mapping[str | None, str]) -> Sentence:
    """`owners`: zu jeder Kennung einer Sitzung, wie ihre Person heißt."""
    names: Sentence = NAMES[parts[0]]
    for part in parts[1:]:
        names = sentence("alert.strain_and", one=names, other=NAMES[part])
    now = levels(usage.machine)
    who = _biggest(max(parts, key=lambda part: now[part]), usage.rows, owners)
    if who is None:
        return sentence("alert.strain", parts=names)
    return sentence("alert.strain_most", parts=names, who=who)


def _biggest(
    part: Part, rows: tuple[NamedLoad, ...], owners: Mapping[str | None, str]
) -> str | Sentence | None:
    found = [
        (_OF[part](program), program.name, owners.get(row.session))
        for row in rows
        for program in row.load.programs
        if program.name not in _NOT_ONE_PROGRAM
    ]
    need, program, person = max(found, key=lambda each: each[0], default=(0, "", None))
    if not need:
        return None
    return sentence("alert.strain_who", program=program, name=person) if person else program
