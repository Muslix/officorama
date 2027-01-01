"""Die Zahlen aller Boards für den Stand, alle paar Sekunden gefragt."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime

from officorama.board.application.measuring import cards_of
from officorama.board.application.meeting import undecided
from officorama.board.domain.card import Column
from officorama.board.domain.dispatch import MATTERS, dispatch_of
from officorama.board.domain.finishing import finished
from officorama.board.domain.gate_notices import TELLS, notices_in
from officorama.board.domain.history import (
    FILE,
    OFFICE,
    TITLE,
    What,
    comes_from_file,
    last_move,
)
from officorama.board.domain.meetings import last_held, running
from officorama.board.domain.open_cards import LANDS, open_cards
from officorama.board.domain.reforms import judged
from officorama.board.domain.stints import BEGINS, ENDS, worked_cards
from officorama.board.domain.tally import Known, Tally, tally
from officorama.board.ports.store import Sheet, Store


class Counting:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._last: dict[str, Tally] = {}

    def tallies(self) -> Mapping[str, Tally]:
        """Je Büro, an dessen Board schon einmal etwas geschah. Ganz gelesen wird nur, wo sich etwas
        geändert hat."""
        tallies: dict[str, Tally] = {}
        for office, change in self._store.changes().items():
            known = self._last.get(office)
            if known is None or known.change != change:
                with self._store.reading(office) as sheet:
                    known = tally(
                        sheet.contents(),
                        change,
                        sheet.latest(What.HANDED_OVER),
                        completed(sheet),
                        known_at(sheet),
                        finished(
                            sheet.contents(),
                            sheet.latest(What.SUBMITTED),
                            sheet.latest(What.TAKEN),
                            sheet.latest(What.HANDED_OVER),
                        ),
                        worked_cards(sheet.contents(), sheet.every((*BEGINS, *ENDS))),
                        sheet.every((What.CREATED, What.ARRIVED, What.SHELVED)),
                        sheet.observations(),
                    )
                    dispatch = dispatch_of(sheet.contents(), sheet.every(MATTERS))
                    notices = tuple(notices_in(sheet.contents(), sheet.every(TELLS)))
                    loose = open_cards(sheet.contents(), sheet.every(LANDS))
                    known = replace(known, dispatch=dispatch, notices=notices, open_cards=loose)
                    known = _with_meetings(known, sheet)
            tallies[office] = known
        self._last = tallies
        return tallies


def _with_meetings(known: Tally, sheet: Sheet) -> Tally:
    meetings, reforms = sheet.meetings(), sheet.reforms()
    waiting, held = undecided(reforms), last_held(meetings)
    filed = (each for each in reforms if held and each.filed and each.number == held.reform)
    return replace(
        known,
        rules=tuple(each for each in reforms if each.rule),
        proposal=judged(waiting, cards_of(sheet)) if waiting else None,
        guidelines=tuple(sheet.guidelines()),
        heard=sheet.heard(),
        pace=sheet.pace(),
        lead_decides=sheet.lead_decides(),
        recurring=tuple(sheet.recurring()),
        running_meeting=running(meetings),
        held_meeting=held,
        filed_change=next((each.change for each in filed), ""),
    )


_FINISHING = (What.APPROVED, What.ARRIVED, What.RESTORED)


def completed(sheet: Sheet) -> Mapping[int, datetime]:
    """Seit wann jede fertige Karte fertig ist, soweit es im Verlauf steht."""
    found: dict[int, datetime] = {}
    for number, card in sheet.contents().cards.items():
        if card.column is Column.DONE and not card.hidden:
            for entry in sheet.entries(number):
                if entry.what in _FINISHING:
                    found[number] = entry.at
    return found


def known_at(sheet: Sheet) -> Known:
    contents = sheet.contents()
    titles: dict[bool, set[str]] = {False: set(), True: set()}
    for question in contents.questions.values():
        titles[question.hidden].add(question.text)
    for number, card in contents.cards.items():
        former = (entry.before.get(TITLE) for entry in sheet.entries(number))
        titles[card.hidden] |= {card.texts.title, *filter(None, former)}
    known = Known(frozenset(titles[False]), frozenset(titles[True]))
    move = last_move(sheet.entries(OFFICE))
    if move is None or not comes_from_file(move):
        return replace(known, returned=bool(move and move.what is What.MOVED_OUT))
    return replace(known, before=move.before[FILE], rest=move.text)
