"""Stellt Karten zu. Was hier steht, gilt: Erst der Eintrag am Board, dann die Nachricht. So geht
jede Karte genau einmal hinaus, auch wenn zwei zugleich fragen oder das Programm dazwischen endet
(docs/adr/0050-aufgaben-zustellen.md)."""

from collections.abc import Callable, Collection
from dataclasses import replace
from datetime import datetime

from officorama.board.domain.actors import THE_OFFICE, Actor, Meant
from officorama.board.domain.card import Column
from officorama.board.domain.dispatch import MATTERS, Dispatch, dispatch_of, fits
from officorama.board.domain.history import Entry, What
from officorama.board.domain.rules import held_by
from officorama.board.ports.store import Sheet, Store
from officorama.shared.roles import LEAD


class Delivering:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def look(self, office: str) -> Dispatch:
        """Von eben, nicht vom letzten Zählen."""
        with self._store.reading(office) as sheet:
            return _dispatch(sheet)

    def deliver(
        self,
        office: str,
        number: int,
        to: Actor,
        crew: Collection[Actor],
        spared: Collection[str] = (),
    ) -> bool:
        """`False`, wenn sie inzwischen niemandem mehr zuzustellen ist oder `to` schon etwas hat.
        `spared`: siehe `checkers`."""
        with self._store.changing(office) as sheet:
            dispatch = _dispatch(sheet)
            card = next((each for each in dispatch.ready if each.number == number), None)
            busy = held_by(sheet.contents(), to.id) or any(
                each.to.id == to.id for each in dispatch.out
            )
            if card is None or busy or not fits(card, to, crew, spared):
                return False
            self._note(sheet, number, to, What.DELIVERED)
        return True

    def left(self, office: str, number: int, person: str) -> bool:
        """Sie liegt noch da, wie sie zugestellt wurde. Das zählt."""
        return self._close(office, number, person, What.LEFT)

    def withdrawn(self, office: str, number: int, person: str) -> bool:
        """Die Nachricht dazu ist wieder weg. Das zählt nicht."""
        return self._close(office, number, person, What.WITHDRAWN)

    def recalled(self, office: str, number: int, person: str, *, read: bool) -> bool:
        """Jemand anderes hat geurteilt. `read`: Er hatte die Nachricht schon gelesen und erfährt
        es jetzt. `False`, wenn das schon erledigt ist."""
        what = What.SPARED if read else What.WITHDRAWN
        with self._store.changing(office) as sheet:
            for late in _dispatch(sheet).overtaken:
                if (late.out.number, late.out.to.id) == (number, person):
                    self._note(sheet, number, late.out.to, what)
                    return True
        return False

    def to_lead(self, office: str, number: int, lead: str = LEAD) -> bool:
        """`lead`: wie die Leitung in diesem Büro heißt."""
        with self._store.changing(office) as sheet:
            ready = {each.number: each for each in _dispatch(sheet).ready}
            card = ready.get(number)
            if card is None or not card.troubled or card.with_lead:
                return False
            if not card.checking:
                known = sheet.contents().cards[number]
                sheet.save_cards((replace(known, meant_for=Meant(lead)),))
            self._note(sheet, number, THE_OFFICE, What.TO_LEAD)
        return True

    def to_nobody(self, office: str, number: int, person: str) -> bool:
        """`person` bekommt keine Karten mehr: Diese verteilt wieder die Leitung. `False`, wenn sie
        nicht mehr für sie ist oder gerade bei ihr liegt, dann klärt sich erst das."""
        with self._store.changing(office) as sheet:
            card = sheet.contents().cards.get(number)
            if not card or not card.meant_for or card.meant_for.person != person:
                return False
            is_out = any(each.number == number for each in _dispatch(sheet).out)
            if card.column is not Column.NEXT or is_out:
                return False
            sheet.save_cards((replace(card, meant_for=None),))
            self._note(sheet, number, THE_OFFICE, What.ASSIGNED)
        return True

    def _close(self, office: str, number: int, person: str, what: What) -> bool:
        """`False`, wenn sie nicht mehr bei ihm unterwegs ist, etwa weil er sie gerade nahm."""
        with self._store.changing(office) as sheet:
            for each in _dispatch(sheet).out:
                if (each.number, each.to.id) == (number, person):
                    self._note(sheet, number, each.to, what)
                    return True
        return False

    def _note(self, sheet: Sheet, number: int, who: Actor, what: What) -> None:
        sheet.add(Entry(number, self._now(), who, what))


def _dispatch(sheet: Sheet) -> Dispatch:
    return dispatch_of(sheet.contents(), sheet.every(MATTERS))
