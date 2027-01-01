"""Wer mit seiner Karte fertig ist und was als Nächstes für wen bereitliegt: Danach richtet sich, ob
jemand mit leerem Kontext weitermacht (docs/adr/0042-frisch-weitermachen.md)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Priority
from officorama.board.domain.history import Entry
from officorama.board.domain.rules import waits_for

_URGENCY = {priority: place for place, priority in enumerate(Priority)}


@dataclass(frozen=True, slots=True)
class Finished:
    """Eine Karte, die jemand abgab."""

    number: int
    by: str
    """Kennung dessen, der daran gearbeitet hat, auch wenn der Nutzer sie für ihn abgab."""
    at: datetime
    handed: bool
    """Seine Übergabe steht daran, geschrieben, seit er die Karte zuletzt nahm."""
    files: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Coming:
    """Eine Karte, die jemand sofort nehmen könnte."""

    number: int
    meant_for: Meant
    files: tuple[str, ...] = ()


def finished(
    contents: Contents,
    submitted: Iterable[Entry],
    taken: Iterable[Entry],
    handovers: Iterable[Entry],
) -> tuple[Finished, ...]:
    """Je Person die letzte. Eine ausgeblendete Karte zählt nicht."""
    takes, written = _latest(taken), _latest(handovers)
    last: dict[str, Finished] = {}
    for entry in sorted(submitted, key=lambda entry: entry.at):
        card = contents.cards[entry.number]
        if card.hidden:
            continue
        who = _worker(card, entry.who).id
        took, handed = takes.get((card.number, who)), written.get((card.number, who))
        last[who] = Finished(
            number=card.number,
            by=who,
            at=entry.at,
            # Von einer früheren Runde an derselben Karte weiß die nächste Sitzung sonst zu wenig.
            handed=handed is not None and (took is None or handed >= took),
            files=card.texts.files,
        )
    return tuple(last.values())


def coming(contents: Contents) -> tuple[Coming, ...]:
    found = [
        (_URGENCY[card.priority], card.place, Coming(card.number, card.meant_for, card.texts.files))
        for card in contents.cards.values()
        if card.column is Column.NEXT
        and card.meant_for
        and not card.hidden
        and not waits_for(card, contents)
    ]
    return tuple(each for _, _, each in sorted(found, key=lambda row: row[:2]))


def _latest(entries: Iterable[Entry]) -> dict[tuple[int, str], datetime]:
    return {
        (each.number, each.who.id): each.at for each in sorted(entries, key=lambda entry: entry.at)
    }


def _worker(card: Card, who: Actor) -> Actor:
    return card.builders[-1] if who.is_user and card.builders else who
