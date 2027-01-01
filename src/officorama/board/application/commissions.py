"""Aufträge schreiben, ablegen und lesen, wie weit sie sind (docs/adr/0082-auftraege.md)."""

from collections.abc import Callable
from datetime import datetime

from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, Verdict
from officorama.board.domain.commission import (
    Progress,
    commission_of,
    commissioned,
    progress_of,
    put_away,
    split_up,
)
from officorama.board.domain.history import OFFICE, Entry, What
from officorama.board.ports.store import Store


class Commissions:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def look(self, office: str, number: int) -> Progress:
        """Auch ein abgelegter."""
        with self._store.reading(office) as sheet:
            commission = commission_of(sheet.commissions(), number, hidden=True)
            return progress_of(commission, sheet.contents())

    def unwanted(self, office: str, number: int) -> tuple[Card, ...]:
        """Was der Nutzer daraus ablehnte oder ausblendete. Was eine Sicherung ausblendete, fehlt
        hier: Deren Eintrag nennt die Sicherung, und das wollte er vielleicht nicht."""
        with self._store.reading(office) as sheet:
            hidings = sorted(sheet.latest(What.HIDDEN), key=lambda entry: entry.at)
            last = {entry.number: entry.text for entry in hidings}
            return tuple(
                card
                for card in sheet.contents().cards.values()
                if card.commission == number
                and card.hidden
                and (card.verdict is Verdict.NO or last.get(card.number) == "")
            )

    def write(self, office: str, text: str, actor: Actor) -> int:
        with self._store.changing(office) as sheet:
            at = self._now()
            new = commissioned(text, at, actor, sheet.commissions())
            sheet.save_commissions((new,))
            sheet.add(Entry(OFFICE, at, actor, What.COMMISSIONED, str(new.number)))
        return new.number

    def split(self, office: str, number: int, text: str, actor: Actor) -> Progress:
        """Die Leitung meldet: Alle Wünsche darin sind Karten."""
        with self._store.changing(office) as sheet:
            contents = sheet.contents()
            new = split_up(commission_of(sheet.commissions(), number), text, actor, contents)
            sheet.save_commissions((new,))
            sheet.add(Entry(OFFICE, self._now(), actor, What.COMMISSIONED, str(number)))
            return progress_of(new, contents)

    def hide(self, office: str, number: int, actor: Actor, *, hidden: bool = True) -> bool:
        """`False`, wenn es schon so war. Mit `hidden=False` steht er wieder da."""
        with self._store.changing(office) as sheet:
            old = commission_of(sheet.commissions(), number, hidden=True)
            new = put_away(old, hidden, actor, sheet.contents())
            if new != old:
                sheet.save_commissions((new,))
                sheet.add(Entry(OFFICE, self._now(), actor, What.COMMISSIONED, str(number)))
            return new != old
