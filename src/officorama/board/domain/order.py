"""Wo eine Karte in ihrer Spalte liegt."""

from dataclasses import dataclass, replace

from officorama.board.domain.card import Card, Column, Contents, Priority

_URGENCY = {priority: rank for rank, priority in enumerate(Priority)}


@dataclass(frozen=True, slots=True)
class Spot:
    """Wohin jemand eine Karte zieht: vor die eine, hinter die andere oder zwischen beide.

    Es gilt die Nachbarin, die noch in dieser Spalte liegt, zuerst `before`. Liegt keine mehr dort,
    gilt der Platz, den die Karte von selbst bekäme: Wer zieht, während eine Sitzung etwas ändert,
    soll nicht noch einmal ziehen müssen.
    """

    before: int | None = None
    after: int | None = None


ANYWHERE = Spot()


def placed(card: Card, contents: Contents, spot: Spot = ANYWHERE) -> tuple[Card, ...]:
    """Die Karte an ihrem Platz und jede, die dafür rückt."""
    row = sorted(
        (
            other
            for other in contents.cards.values()
            if other.column is card.column and other.number != card.number
        ),
        key=lambda other: other.place,
    )
    row.insert(_drawn_to(spot, row, _own_place(card, row)), card)
    return tuple(
        replace(each, place=place)
        for place, each in enumerate(row)
        if each.place != place or each is card
    )


def _drawn_to(spot: Spot, row: list[Card], otherwise: int) -> int:
    numbers = [other.number for other in row]
    if spot.before in numbers:
        return numbers.index(spot.before)
    if spot.after in numbers:
        return numbers.index(spot.after) + 1
    return otherwise


def _own_place(card: Card, row: list[Card]) -> int:
    """Hinter allem, was mindestens so dringend ist. Fertiges kommt einfach ans Ende."""
    if card.column is Column.DONE:
        return len(row)
    urgency = _URGENCY[card.priority]
    ahead = (place for place, other in enumerate(row, 1) if _URGENCY[other.priority] <= urgency)
    return max(ahead, default=0)
