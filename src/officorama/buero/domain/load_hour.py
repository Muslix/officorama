"""Die Last der letzten Stunde, um zurückzublicken. Sie steht nur im Speicher.

Je 15 Sekunden bleibt ein Mittelwert. Auch er ergibt zusammen den Rechner: Wer nur einen Teil der
Zeit da war, zählt für den Rest als 0.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from officorama.buero.domain.readings import Load, NamedLoad, Offices, People, Program, Usage
from officorama.buero.domain.state import loads_by_person, owners_of

KEPT = timedelta(hours=1)
STEP = timedelta(seconds=15)


@dataclass(frozen=True, slots=True)
class Moment:
    at: datetime
    """Beginn der 15 Sekunden."""
    machine: Load
    rows: tuple[NamedLoad, ...]


@dataclass(frozen=True, slots=True)
class SharedMoment:
    """Derselbe Augenblick, verteilt auf die Personen, die es jetzt gibt."""

    at: datetime
    machine: Load
    people: Mapping[str, Load]
    others: tuple[NamedLoad, ...]


class LoadHour:
    def __init__(self) -> None:
        self._past: list[Moment] = []
        self._begin: datetime | None = None
        self._samples: list[Usage] = []
        self._latest: datetime | None = None

    def add(self, at: datetime, usage: Usage) -> None:
        """Eine Messung. Fällt eine aus, bleibt eine Lücke: „unbekannt“ ist nicht 0 %."""
        if usage.machine is None:
            return
        begin = at.replace(second=at.second - at.second % STEP.seconds, microsecond=0)
        if begin != self._begin:
            # Wird die Uhr zurückgestellt, gilt, was danach gemessen wird.
            self._past = [each for each in self._all() if begin - KEPT - STEP < each.at < begin]
            self._begin, self._samples = begin, []
        elif at == self._latest:
            self._samples.pop()  # In der angehaltenen Vorführung vergeht keine Zeit.
        self._samples.append(usage)
        self._latest = at

    def until(self, now: datetime) -> tuple[Moment, ...]:
        """Der älteste Augenblick beginnt kurz vor der Stunde, damit am Rand nichts fehlt."""
        return tuple(each for each in self._all() if now - KEPT - STEP < each.at)

    def _all(self) -> list[Moment]:
        if self._begin is None:
            return []
        return [*self._past, _mean(self._begin, self._samples)]


def shared(moments: Iterable[Moment], offices: Offices, people: People) -> tuple[SharedMoment, ...]:
    """Zugeordnet wird erst beim Zeigen: Nach `/clear` gehört auch das Alte zur selben Person."""
    known = {office.id for office in offices}
    owners = owners_of(person for person in people if person.office in known)
    return tuple(
        SharedMoment(
            at=moment.at,
            machine=moment.machine,
            people=loads_by_person(moment.rows, owners),
            others=tuple(row for row in moment.rows if row.session not in owners),
        )
        for moment in moments
    )


def _mean(at: datetime, samples: Sequence[Usage]) -> Moment:
    found: defaultdict[str, list[NamedLoad]] = defaultdict(list)
    for usage in samples:
        for row in usage.rows:
            found[row.session or row.name].append(row)
    rows = tuple(
        replace(each[-1], load=_mean_load([row.load for row in each], len(samples)))
        for each in found.values()
    )
    machines = [usage.machine for usage in samples if usage.machine]
    return Moment(
        at,
        Load(
            cpu=sum(machine.cpu for machine in machines) / len(samples),
            ram_mb=sum(row.load.ram_mb for row in rows),
            gpu=sum(machine.gpu for machine in machines) / len(samples),
            vram_mb=sum(row.load.vram_mb for row in rows),
        ),
        rows,
    )


def _mean_load(loads: Sequence[Load], samples: int) -> Load:
    found: defaultdict[str, list[Program]] = defaultdict(list)
    for load in loads:
        for program in load.programs:
            found[program.name].append(program)
    return Load(
        cpu=sum(load.cpu for load in loads) / samples,
        ram_mb=round(sum(load.ram_mb for load in loads) / samples),
        gpu=sum(load.gpu for load in loads) / samples,
        vram_mb=round(sum(load.vram_mb for load in loads) / samples),
        programs=tuple(
            Program(
                name=name,
                count=max(program.count for program in each),
                cpu=sum(program.cpu for program in each) / samples,
                ram_mb=round(sum(program.ram_mb for program in each) / samples),
                gpu=sum(program.gpu for program in each) / samples,
                vram_mb=round(sum(program.vram_mb for program in each) / samples),
            )
            for name, each in found.items()
        ),
    )
