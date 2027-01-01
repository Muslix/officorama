"""Welche geprüften Karten noch auf den Hauptbranch müssen, und wie oft es schon scheiterte
(docs/adr/0065-merge-schlange.md). Es folgt aus dem Verlauf, darum gilt es auch nach einem
Neustart."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Priority
from officorama.board.domain.history import Entry, What

TOO_OFT = 2
"""So oft versucht es das Büro von selbst. Danach muss jemand urteilen."""
TELLS = (What.APPROVED, What.REOPENED, What.BOUNCED, What.CHECK_AGAIN, What.MERGED)
"""Diese Einträge braucht `landings`."""
_URGENCY = {priority: rank for rank, priority in enumerate(Priority)}


@dataclass(frozen=True, slots=True)
class Landing:
    """Eine Karte, deren Branch geprüft und noch nicht zusammengeführt ist."""

    number: int
    title: str
    priority: Priority
    approved: datetime
    """Wann sie zuletzt ihr „gut“ bekam."""
    failed: int
    """So oft kam sie seit dem letzten Zusammenführen zurück."""
    builder: Actor | None
    """Wer sie zuletzt gebaut hat."""
    meant_for: Meant | None

    @property
    def given_up(self) -> bool:
        return self.failed >= TOO_OFT


@dataclass(frozen=True, slots=True)
class Landings:
    waiting: tuple[Landing, ...] = ()
    """Unter „Fertig“, die nächste zuerst: nach Priorität, dann, wer am längsten wartet."""
    returned: tuple[Landing, ...] = ()
    """Kamen vom Zusammenführen zurück und liegen wieder unter „Prüfen“. Vielleicht gilt ihr „gut“
    noch."""


def landings(contents: Contents, entries: Iterable[Entry]) -> Landings:
    """`entries` sind die aus `TELLS`, in beliebiger Reihenfolge."""
    trails = defaultdict[int, _Trail](_Trail)
    for entry in sorted(entries, key=lambda entry: entry.at):
        trails[entry.number] = trails[entry.number].after(entry)
    waiting: list[Landing] = []
    returned: list[Landing] = []
    for card in contents.cards.values():
        trail = trails[card.number]
        if card.hidden or trail.approved is None:
            continue
        landing = _landing(card, trail, trail.approved)
        if card.column is Column.DONE:
            waiting.append(landing)
        elif card.column is Column.CHECKING and trail.returned and not landing.given_up:
            returned.append(landing)
    waiting.sort(key=lambda each: (_URGENCY[each.priority], each.approved, each.number))
    return Landings(tuple(waiting), tuple(returned))


@dataclass(frozen=True, slots=True)
class _Trail:
    approved: datetime | None = None
    failed: int = 0
    returned: bool = False

    def after(self, entry: Entry) -> _Trail:
        match entry.what:
            case What.APPROVED:
                return replace(self, approved=entry.at, returned=False)
            case What.BOUNCED:
                return replace(self, failed=self.failed + 1, returned=True)
            case What.MERGED:
                return _Trail()
            case _:
                return replace(self, approved=None, returned=False)


def _landing(card: Card, trail: _Trail, approved: datetime) -> Landing:
    return Landing(
        card.number,
        card.texts.title,
        card.priority,
        approved,
        trail.failed,
        card.builders[-1] if card.builders else None,
        card.meant_for,
    )
