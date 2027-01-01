"""Was das Zusammenführen von selbst an den Karten tut (docs/adr/0065-merge-schlange.md). Jeder
Schritt sieht in demselben Augenblick nach, ob er noch gilt, und geschieht dann ganz oder gar
nicht."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime

from officorama.board.application.rows import save_row
from officorama.board.domain.actors import THE_OFFICE, Meant
from officorama.board.domain.card import Card, Column
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.history import Entry, What
from officorama.board.domain.landing import TELLS, Landing, Landings, landings
from officorama.board.domain.order import placed
from officorama.board.domain.rules import freed_by
from officorama.board.domain.wording import LONGEST_NOTE
from officorama.board.ports.store import Sheet, Store


class LandingCards:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def look(self, office: str) -> Landings:
        """Leer, solange nie etwas am Board geschah."""
        if not self._store.changes().get(office, 0):
            return Landings()
        with self._store.reading(office) as sheet:
            return _landings(sheet)

    def bounce(self, office: str, landing: Landing, why: str, to: Meant) -> bool:
        """Zurück unter „Als Nächstes“, für `to`. `False`, wenn sie inzwischen nicht mehr
        darauf wartet: Dann hat jemand anderes etwas mit ihr vor."""

        def back(card: Card) -> Card:
            return replace(card, column=Column.NEXT, meant_for=to)

        return self._step(office, landing, back, What.BOUNCED, why)

    def check_again(self, office: str, landing: Landing, why: str) -> bool:
        """Zurück unter „Prüfen“. `False` wie bei `bounce`."""

        def back(card: Card) -> Card:
            return replace(card, column=Column.CHECKING)

        return self._step(office, landing, back, What.CHECK_AGAIN, why)

    def still_good(self, office: str, landing: Landing, why: str) -> bool:
        """Ihr „gut“ von vorhin gilt weiter. `False`, wenn schon jemand geurteilt hat."""

        def done(card: Card) -> Card:
            return replace(card, column=Column.DONE)

        return self._step(office, landing, done, What.APPROVED, why)

    def handed_in(self, office: str) -> Mapping[int, HandedIn]:
        """Was geprüft wird oder ist und wovon Git noch nicht sagte, wie es ausging."""
        if not self._store.changes().get(office, 0):
            return {}
        with self._store.reading(office) as sheet:
            return {
                card.number: card.handed_in
                for card in sheet.contents().cards.values()
                if card.column in (Column.CHECKING, Column.DONE)
                and not card.hidden
                and card.handed_in
                and card.handed_in.is_open
            }

    def reach(self, office: str, news: Mapping[int, HandedIn]) -> bool:
        """Trägt ein, was Git jetzt dazu sagt. Gab inzwischen jemand einen anderen Stand ab, gilt
        der. `False`, wenn sich nichts änderte."""
        with self._store.changing(office) as sheet:
            before = sheet.contents()
            changed = {
                number: replace(card, handed_in=handed)
                for number, handed in news.items()
                if (card := before.cards.get(number))
                and card.handed_in
                and card.handed_in.tip == handed.tip
                and card.handed_in != handed
            }
            sheet.save_cards(changed.values())
            for number, handed in news.items():
                if number in changed:
                    reach = handed.reached.reach.value
                    sheet.add(Entry(number, self._now(), THE_OFFICE, What.REACHED, reach))
            # Erst jetzt: Kamen zwei zugleich an, wird frei, wer beide braucht, aber nur einmal.
            freed: set[int] = set()
            for number in changed:
                for card in freed_by(number, before, sheet.contents()):
                    if card.number not in freed:
                        freed.add(card.number)
                        note = Entry(card.number, self._now(), THE_OFFICE, What.FREED, str(number))
                        sheet.add(note)
        return bool(changed)

    def _step(
        self, office: str, landing: Landing, change: Callable[[Card], Card], what: What, why: str
    ) -> bool:
        with self._store.changing(office) as sheet:
            known = _landings(sheet)
            there = known.returned if what is What.APPROVED else known.waiting
            asked = landing.number, landing.approved
            if asked not in [(each.number, each.approved) for each in there]:
                return False
            before = sheet.contents()
            save_row(sheet, placed(change(before.cards[landing.number]), before))
            at = self._now()
            sheet.add(Entry(landing.number, at, THE_OFFICE, what, why[:LONGEST_NOTE]))
            for card in freed_by(landing.number, before, sheet.contents()):
                freed = str(landing.number)
                sheet.add(Entry(card.number, at, THE_OFFICE, What.FREED, freed))
        return True


def _landings(sheet: Sheet) -> Landings:
    return landings(sheet.contents(), sheet.every(TELLS))
