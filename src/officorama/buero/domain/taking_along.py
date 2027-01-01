"""Übergaben von früher, die noch in Dateien liegen (docs/adr/0072). Erst nimmt jede Rolle mit, was
nur dort steht, denn die nächste Sitzung machte ohne sie weiter. Dann räumt eine Sitzung sie weg:
Das Büro ändert nichts im Projekt."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime

from officorama.buero.domain.bringing import Outlived, outlived_rules
from officorama.buero.domain.handovers import last_handed
from officorama.buero.domain.readings import Condition, HandedOver, People, Person, Teams
from officorama.team.domain.old_handovers import OldHandover


@dataclass(frozen=True, slots=True)
class LeftInFile:
    """Eine Übergabe, die nur in der Datei steht und noch nicht am Board."""

    office: str
    role: str
    file: str
    person: Person | None
    """Sie hat die Rolle und kann die Übergabe mitnehmen; `None`, wenn gerade niemand sie hat."""


@dataclass(frozen=True, slots=True)
class OldFiles:
    """Was in einem Büro noch daliegt und niemand mehr liest."""

    office: str
    files: tuple[str, ...]
    newer: tuple[str, ...] = ()
    """Davon die, in die nach der letzten Übergabe am Board noch jemand schrieb. Sicher ist das
    nicht: Nach dem Wechsel eines Branches ist jede Datei neu."""


@dataclass(frozen=True, slots=True)
class FromBefore:
    left: tuple[LeftInFile, ...] = ()
    """Je Rolle höchstens eine."""
    files: tuple[OldFiles, ...] = ()
    """Alle, die noch daliegen, auch die mit einer Übergabe aus `left`."""
    rules: tuple[Outlived, ...] = ()
    """Dateien, deren Arbeitsregeln schon am Board stehen."""


def from_before(teams: Teams, handed: HandedOver | None, people: People) -> FromBefore:
    """`handed` ist `None`, solange das Board nie gelesen wurde: Dann fehlte dort jede."""
    if handed is None:
        return FromBefore()
    return FromBefore(
        tuple(_left(teams, handed, people)),
        tuple(
            _files(office, team.old_handovers, handed, people)
            for office, team in teams.items()
            if team.old_handovers
        ),
        tuple(filter(None, (outlived_rules(office, team) for office, team in teams.items()))),
    )


def _files(
    office: str, found: Iterable[OldHandover], handed: HandedOver, people: People
) -> OldFiles:
    newer: dict[str, None] = {}
    for old in found:
        at_board = _at_board(office, old, handed, people)
        if old.written and at_board and old.written > at_board:
            newer[old.file] = None
    return OldFiles(office, tuple(dict.fromkeys(old.file for old in found)), tuple(newer))


def _holders(office: str, old: OldHandover, people: People) -> list[Person]:
    return [
        person
        for person in people
        if person.office == office and (person.role or "").casefold() == old.role.casefold()
    ]


def _at_board(office: str, old: OldHandover, handed: HandedOver, people: People) -> datetime | None:
    """Wann diese Rolle zuletzt am Board übergeben hat."""
    holders = {person.id for person in _holders(office, old, people)}
    return last_handed(handed.get(office, ()), holders, old.role)


def _left(teams: Teams, handed: HandedOver, people: People) -> Iterator[LeftInFile]:
    for office, team in teams.items():
        for old in team.old_handovers:
            if old.written is None:
                continue
            if _at_board(office, old, handed, people) is None:
                holders = _holders(office, old, people)
                here = (each for each in holders if each.condition is not Condition.AWAY)
                yield LeftInFile(office, old.role, old.file, next(here, None))
