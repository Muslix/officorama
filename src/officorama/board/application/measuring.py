"""Zahlen über fertige Karten, und die Änderungen am Ablauf, die man daran misst."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.former import FiledRound, former_changes, former_meetings
from officorama.board.domain.history import OFFICE, ROUND, Entry, What
from officorama.board.domain.measuring import (
    NEEDED,
    Figures,
    MeasuredCard,
    done_at,
    measured,
)
from officorama.board.domain.meetings import Meeting
from officorama.board.domain.reforms import (
    Filed,
    Judged,
    Reform,
    ReformDraft,
    judged,
    proposed,
    with_case,
    with_hint,
    without_case,
)
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.stints import BEGINS, ENDS, Stint, stints_of, worked_cards
from officorama.board.ports.store import Sheet, Store


@dataclass(frozen=True, slots=True)
class Numbers:
    cards: tuple[MeasuredCard, ...] = ()
    """Die zuletzt fertige zuerst."""
    reforms: tuple[Judged, ...] = ()
    """Die neueste zuerst."""
    lead_decides: bool = False
    """Der Nutzer überlässt der Leitung, was aus einem Meeting kommt."""


@dataclass(frozen=True, slots=True)
class Unmeasured:
    """Eine fertige Karte, an der das Büro noch nichts gemessen hat."""

    number: int
    done: datetime
    held: tuple[Stint, ...]
    """Wer sie wann hatte, das Älteste zuerst."""
    worked: tuple[Stint, ...]
    """Dasselbe ohne die Zeit, in der er an einer anderen saß."""
    before: datetime | None
    """Wann ihre erste Person davor zuletzt eine andere nahm."""


class Measuring:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def look(self, office: str) -> Numbers:
        """Leer, solange nie etwas am Board geschah."""
        if not self._store.changes().get(office, 0):
            return Numbers()
        with self._store.reading(office) as sheet:
            cards, reforms = cards_of(sheet), sheet.reforms()
            lead_decides = sheet.lead_decides()
        found = [judged(each, cards, reforms) for each in reforms]
        return Numbers(cards[::-1], tuple(reversed(found)), lead_decides)

    def propose(self, office: str, draft: ReformDraft, actor: Actor) -> int:
        with self._store.changing(office) as sheet:
            reform = proposed(draft, sheet.reforms(), cards_of(sheet), actor, self._now())
            self._save(sheet, reform, actor)
        return reform.number

    def add_case(self, office: str, number: int, text: str, value: float, actor: Actor) -> None:
        with self._store.changing(office) as sheet:
            reform = with_case(reform_of(sheet, number), text, value, actor, self._now())
            self._save(sheet, reform, actor)

    def leave_out(self, office: str, number: int, case: int, why: str, actor: Actor) -> None:
        """`why` leer: Der Fall zählt wieder."""
        with self._store.changing(office) as sheet:
            reform = reform_of(sheet, number)
            new = without_case(reform, case, why, cards_of(sheet), actor, self._now())
            self._save(sheet, new, actor)

    def hint(self, office: str, number: int, text: str, actor: Actor) -> None:
        with self._store.changing(office) as sheet:
            reform = reform_of(sheet, number)
            new = with_hint(reform, text, actor, self._now())
            if new is not reform:
                self._save(sheet, new, actor)

    def still_in_files(
        self, office: str, rows: Iterable[Filed], rounds: Iterable[FiledRound]
    ) -> int:
        """Wie viele Änderungen und Meetings aus den Dateien am Board fehlen oder dort älter
        sind."""
        with self._store.reading(office) as sheet:
            changes, meetings = _former(sheet, rows, rounds)
        return len(changes) + len(meetings)

    def take_over(self, office: str, rows: Iterable[Filed], rounds: Iterable[FiledRound]) -> None:
        """Alles oder nichts, und ein zweites Mal ändert nichts."""
        with self._store.changing(office) as sheet:
            changes, meetings = _former(sheet, rows, rounds)
            for reform in changes:
                self._save(sheet, reform, USER)
            for each, meeting in meetings:
                sheet.save_meeting(meeting)
                number, origin = str(meeting.number), {ROUND: str(each.number)}
                sheet.add(Entry(OFFICE, self._now(), USER, What.MEETING, number, origin))

    def unmeasured(self, office: str) -> tuple[Unmeasured, ...]:
        with self._store.reading(office) as sheet:
            contents, known = sheet.contents(), sheet.figures()
            entries = sorted(sheet.every((*BEGINS, *ENDS)), key=lambda entry: entry.at)
            wanted = {
                card.number: card.done
                for card in cards_of(sheet)
                if card.number not in known or known[card.number].done != card.done
            }
        worked = {card.number: card.stints for card in worked_cards(contents, entries)}
        begun = [(entry.who.id, entry.at) for entry in entries if entry.what is What.TAKEN]
        found: list[Unmeasured] = []
        for number, done in wanted.items():
            log = [entry for entry in entries if entry.number == number]
            held = tuple(stints_of(contents, number, log))
            first = held[0] if held else None
            before = max(
                (at for who, at in begun if first and who == first.person and at < first.since),
                default=None,
            )
            found.append(Unmeasured(number, done, held, worked.get(number, ()), before))
        return tuple(found)

    def record(self, office: str, number: int, figures: Figures) -> None:
        """Das ist keine Änderung am Board. Ist die Karte inzwischen wieder offen, gilt es nicht."""
        with self._store.changing(office) as sheet:
            if done_at(sheet.entries(number)) == figures.done:
                sheet.save_figures(number, figures)

    def _save(self, sheet: Sheet, reform: Reform, actor: Actor) -> None:
        sheet.save_reform(reform)
        sheet.add(Entry(OFFICE, self._now(), actor, What.REFORMED, str(reform.number)))


def cards_of(sheet: Sheet) -> tuple[MeasuredCard, ...]:
    return measured(sheet.contents(), sheet.every(NEEDED), sheet.figures())


def reform_of(sheet: Sheet, number: int) -> Reform:
    for reform in sheet.reforms():
        if reform.number == number:
            return reform
    raise RefusedError(Reason.NO_CHANGE, number=number)


def _former(
    sheet: Sheet, rows: Iterable[Filed], rounds: Iterable[FiledRound]
) -> tuple[tuple[Reform, ...], tuple[tuple[FiledRound, Meeting], ...]]:
    """Was aus den Dateien noch fehlt. Die Meetings zeigen schon auf die Änderungen, wie sie danach
    sind."""
    rounds = tuple(rounds)
    known, meetings, origins = sheet.reforms(), sheet.meetings(), _origins(sheet)
    changes = former_changes(rows, rounds, known, meetings, origins)
    then = {each.number: each for each in (*known, *changes)}
    return changes, former_meetings(rounds, meetings, tuple(then.values()), origins)


def _origins(sheet: Sheet) -> Mapping[int, int]:
    """Je Meeting aus einer Datei von früher die Runde, die es dort war."""
    return {
        int(each.text): int(each.before[ROUND])
        for each in sheet.entries(OFFICE)
        if each.what is What.MEETING and ROUND in each.before
    }
