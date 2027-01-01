"""Wer sitzt wo? Niemand wechselt den Tisch, solange die Rolle bleibt."""

from collections.abc import Iterable, Sequence

from officorama.buero.domain.places import Guest, SeatPlan
from officorama.buero.domain.readings import Desk


def seat(present: Iterable[Guest], away: Sequence[Guest], plan: SeatPlan) -> dict[str, Desk]:
    """Wer fehlt, hat keinen Tisch bekommen: Dann sind alle besetzt oder gehören einer Rolle.

    `present` in der Reihenfolge, in der sie kamen. `away` sind nicht da, ihr Tisch bleibt ihnen,
    bis ihn jemand braucht; wer am längsten weg ist, steht vorn und verliert ihn zuerst.
    """
    taken: dict[Desk, str] = {}
    standing: list[Guest] = []
    for guest in present:
        if guest.desk and guest.settled and guest.desk not in taken:
            taken[guest.desk] = guest.id
        else:
            standing.append(guest)
    left = [guest.desk for guest in away if guest.desk]
    for guest in standing:
        if desk := _desk_for(guest, taken, left, plan):
            taken[desk] = guest.id
    for guest in away:
        if guest.desk and guest.desk not in taken:
            taken[guest.desk] = guest.id
    return {guest: desk for desk, guest in taken.items()}


def _desk_for(
    guest: Guest, taken: dict[Desk, str], left: Sequence[Desk], plan: SeatPlan
) -> Desk | None:
    own = plan.of(guest.role)
    unused = [desk for desk in plan.open if desk not in left]
    abandoned = [desk for desk in left if desk in plan.open]
    here = [guest.desk] if plan.may_stay(guest.desk) else []
    wishes = [*([own] if own else []), *here, *unused, *abandoned]
    return next((desk for desk in wishes if desk not in taken), None)
