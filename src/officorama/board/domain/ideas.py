"""Ideen, die es schon gibt oder die der Nutzer nicht will (docs/adr/0051-ideen-entscheiden.md)."""

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.card import Card, Column, Contents, Verdict
from officorama.board.domain.history import Entry
from officorama.board.domain.refusals import Reason, RefusedError

_NO_WORD = re.compile(r"[\W_]+")


@dataclass(frozen=True, slots=True)
class Declined:
    number: int
    title: str
    reason: str = ""


def declined(contents: Contents, refusals: Iterable[Entry]) -> tuple[Declined, ...]:
    """Die zuletzt abgelehnte zuerst."""
    last: Mapping[int, Entry] = {
        entry.number: entry for entry in sorted(refusals, key=lambda entry: entry.at)
    }
    cards = [card for card in contents.cards.values() if card.verdict is Verdict.NO]
    cards.sort(key=lambda card: (last[card.number].at, card.number), reverse=True)
    return tuple(Declined(card.number, card.texts.title, last[card.number].text) for card in cards)


def declined_before(at: datetime, refusals: Iterable[Entry]) -> frozenset[int]:
    """Welche Karten der Nutzer zuletzt davor ablehnte."""
    last = dict[int, datetime]()
    for entry in refusals:
        last[entry.number] = max(entry.at, last.get(entry.number, entry.at))
    return frozenset(number for number, when in last.items() if when < at)


def refuse_twin(
    title: str, column: Column, contents: Contents, outdated: Collection[int] = ()
) -> None:
    """Dieselbe Idee zweimal kostet den Nutzer zweimal Zeit. Erkannt wird nur derselbe Titel, ohne
    auf Groß und Klein, Leerzeichen und Satzzeichen zu achten. Fertiges darf wiederkommen,
    und Abgelehntes, wenn der Nutzer es danach selbst in Auftrag gab (`outdated`)."""
    for card in contents.cards.values():
        if _core(card.texts.title) != _core(title):
            continue
        if card.verdict is Verdict.NO and card.number not in outdated:
            raise RefusedError(Reason.DECLINED, number=card.number)
        if not card.hidden and _is_rival(card, column):
            raise RefusedError(Reason.TWIN, number=card.number)


def _is_rival(card: Card, column: Column) -> bool:
    """Eine Aufgabe neben einer Aufgabe ist Sache der Leitung. Aus einer Idee aber macht nur der
    Nutzer eine, auch nicht sie mit einer zweiten Karte."""
    return card.column is Column.IDEAS or (
        column is Column.IDEAS and card.column is not Column.DONE
    )


def _core(title: str) -> str:
    return _NO_WORD.sub(" ", title).strip().casefold() or title
