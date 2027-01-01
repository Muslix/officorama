"""Wie alt sind die Übergaben? Ampel und Karte fragen beide hier, darum widersprechen sie sich nie.

Sie stehen am Board und sonst nirgends (docs/adr/0072). Wie viel danach noch kam, sagt Git
(docs/adr/0012). Der deutsche Wert steht so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.handing_over import Handed
from officorama.buero.domain.commits import Credit
from officorama.buero.domain.readings import Checkouts, Office, Person
from officorama.buero.domain.responsible import is_meant
from officorama.team.domain.team import Role


class HandoverStand(StrEnum):
    WRITTEN = "geschrieben"
    NONE = "keine"
    NO_ROLE = "keine_rolle"
    NO_GIT = "ohne_git"
    UNREAD = "nicht_gelesen"


@dataclass(frozen=True, slots=True)
class Handover:
    """Die Übergabe einer Person, also die ihrer Rolle."""

    stand: HandoverStand
    written: datetime | None = None
    commits_since: int | None = None
    """So viele hat ihre Rolle seitdem gemacht, ohne Übergabe seit gestern. Ist es mehr als keiner,
    hält das die Ampel auf. `None`, wenn wir es nicht wissen."""


@dataclass(frozen=True, slots=True)
class RoleHandover:
    role: Role
    holders: frozenset[str]
    """Kennungen derer, die sie haben."""
    written: datetime | None
    """`None`, wenn es noch keine gibt."""
    later: tuple[Credit, ...]
    """Was die Rolle danach committet hat. Vorn steht, was zuletzt in einen Branch kam."""


def by_role(
    found: Sequence[Credit],
    roles: Sequence[Role],
    people: Sequence[Person] = (),
    handed: Sequence[Handed] = (),
) -> tuple[RoleHandover, ...]:
    """`found` in der Reihenfolge von Git, `roles` die des Teams, `people` die des Büros.

    Auch Rollen, die nur das Büro kennt, schulden eine."""
    in_team = [
        (role, frozenset(person.id for person in people if is_meant(role.name, person)))
        for role in roles
    ]
    taken = frozenset[str]().union(*(ids for _, ids in in_team))
    return (
        *(
            _of_role(role, ids, [each for each in found if each.role == role], handed)
            for role, ids in in_team
        ),
        *(
            _of_role(role, ids, [each for each in found if _is_by(each, ids)], handed)
            for role, ids in _only_here(people, taken)
        ),
    )


def _only_here(
    people: Iterable[Person], in_team: Collection[str]
) -> Iterator[tuple[Role, frozenset[str]]]:
    """Wer eine Rolle hat, die nicht im Team steht."""
    rest = [(person.role, person.id) for person in people if person.id not in in_team]
    names = {role.casefold(): role for role, _ in rest if role}
    for key, name in names.items():
        yield Role(name, ""), frozenset(id for role, id in rest if role and role.casefold() == key)


def last_handed(handed: Iterable[Handed], people: Collection[str], role: str) -> datetime | None:
    """Wann zuletzt jemand von diesen oder mit dieser Rolle übergeben hat."""
    return max(
        (
            each.at
            for each in handed
            if each.by.id in people or (each.by.role or "").casefold() == role.casefold()
        ),
        default=None,
    )


def _of_role(
    role: Role, holders: frozenset[str], mine: Iterable[Credit], handed: Sequence[Handed]
) -> RoleHandover:
    written = last_handed(handed, holders, role.name)
    later: dict[tuple[datetime, str], Credit] = {}
    for credit in mine:
        if not (written and credit.commit.at <= written):
            later.setdefault(credit.work, credit)
    return RoleHandover(role, holders, written, tuple(later.values()))


def _is_by(credit: Credit, holders: Collection[str]) -> bool:
    return credit.person is not None and credit.person.id in holders


def handover_of(
    person: Person,
    office: Office,
    handovers: Sequence[RoleHandover] | None,
    checkouts: Checkouts,
    roles: Sequence[Role],
) -> Handover | None:
    """`handovers` aus `by_role`, wie für die Ampel; `None`, solange das Board nie gelesen wurde.
    Liefert `None`, wenn sie keine Rolle hat und das Team auch keine nennt."""
    if handovers is None:
        return Handover(HandoverStand.UNREAD)
    mine = [handover for handover in handovers if person.id in handover.holders]
    if not mine:
        return Handover(HandoverStand.NO_ROLE) if roles else None
    if office.id not in checkouts:
        return Handover(HandoverStand.UNREAD)
    if checkouts[office.id] is None:
        return Handover(HandoverStand.NO_GIT)
    # Passen mehrere Rollen, zählt die, der eine fehlt: Nach ihr fragt auch die Ampel.
    handover = next((each for each in mine if each.later), mine[0])
    stand = HandoverStand.WRITTEN if handover.written else HandoverStand.NONE
    return Handover(stand, handover.written, len(handover.later))
