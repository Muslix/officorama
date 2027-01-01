"""Verwaiste Karten: Sie sind in Arbeit, aber wer sie hat, ist nicht mehr da
(docs/adr/0070-von-selbst-weitermachen.md)."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import orphaned
from officorama.board.domain.tally import Tally
from officorama.buero.domain.readings import Condition, Person


class NotOrphanedError(Exception):
    """Die Karte hat inzwischen jemand, der da ist, oder die Person passt nicht mehr zu ihr."""


@dataclass(frozen=True, slots=True)
class Orphan:
    number: int
    by: Actor
    """Wer sie hat und nicht mehr da ist."""
    heirs: tuple[Actor, ...] = ()
    """Wer hier dieselbe Rolle hat und sie bekommen kann. Zuerst, wer keine andere Karte hat."""


def present(people: Iterable[Person]) -> frozenset[str]:
    """Die Kennungen aller, die da sind. Wessen Fenster nur einen Fehler zeigt, ist es nicht."""
    return frozenset(
        person.id
        for person in people
        if person.condition is not Condition.AWAY
        and not (person.terminal and person.terminal.is_lost)
    )


def orphans_of(
    office: str, board: Tally, people: Collection[Person], coming: Collection[str] = ()
) -> tuple[Orphan, ...]:
    """`people` sind die aller Büros. `coming` sind Rollen, mit denen gerade jemand startet: Ihre
    Karten hat er schon, nur zu sehen ist er noch nicht. So lange erbt sie niemand anderes."""
    here = present(people)
    busy = {held.by.id for held in board.held}
    staying = [each for each in people if each.office == office and each.id in here]
    staying.sort(key=lambda person: person.id in busy)
    return tuple(
        Orphan(
            held.number,
            held.by,
            tuple(
                Actor(person.id, person.name, person.role)
                for person in staying
                if _same(person.role, held.by.role) and person.relief is None
            )
            if not any(_same(role, held.by.role) for role in coming)
            else (),
        )
        for held in sorted(orphaned(board.held, here), key=lambda held: held.number)
    )


def holding_up(role: str | None, orphans: Iterable[Orphan]) -> int | None:
    """Die Karte, um die es bei dieser Rolle zuerst geht. So lange bekommt niemand mit ihr von
    selbst eine neue."""
    return next((each.number for each in orphans if _same(role, each.by.role)), None)


def _same(one: str | None, other: str | None) -> bool:
    return bool(one) and (one or "").casefold() == (other or "").casefold()
