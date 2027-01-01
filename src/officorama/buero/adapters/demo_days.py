"""Der Verlauf der Vorführung: Sekunde für Sekunde aus dem Drehbuch, als hätte das Büro ihn
mitgeschrieben."""

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from threading import Lock
from typing import Protocol

from officorama.buero.adapters.demo_script import ScriptPast
from officorama.buero.domain.commits import names_card
from officorama.buero.domain.events import Event, Message
from officorama.buero.domain.marks import WHOLE_PC, marks
from officorama.buero.domain.needs import Needs, needs_of
from officorama.buero.domain.readings import (
    Alert,
    Boards,
    Checkouts,
    Office,
    Offices,
    People,
    Teams,
    Usage,
)
from officorama.buero.domain.spending import Consumption, Spending, total
from officorama.buero.domain.state import Readings, State, assemble
from officorama.buero.ports.daybook import Daybook
from officorama.shared.language import Say
from officorama.sitzungen.domain.fit import Fit, too_small
from officorama.verlauf.application.looking_back import FOUND
from officorama.verlauf.domain.days import Day, Findings, News, ProjectDay, matching, recorded
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import Footprint, Mark, MarkKind, Said, Stretch, beginning

_STEP = 10
"""So viele Sekunden des Drehbuchs liegen zwischen zwei Messungen."""


class ScriptedDay(Protocol):
    """Der Tag der Vorführung, für jede Sekunde ausgerechnet."""

    @property
    def duration(self) -> int: ...
    @property
    def past(self) -> Sequence[ScriptPast]: ...
    def time(self, elapsed: float) -> datetime: ...
    def changes(self, day: int) -> Collection[int]: ...
    def events(self, after: float, until: float) -> tuple[Event, ...]: ...
    def offices(self, _elapsed: float) -> Offices: ...
    def people(self, elapsed: float) -> People: ...
    def teams(self, elapsed: float) -> Teams: ...
    def boards(self, elapsed: float) -> Boards: ...
    def all_alerts(self, elapsed: float) -> Iterable[Alert]: ...
    def checkouts(self, elapsed: float) -> Checkouts: ...
    def spending(self, elapsed: float) -> Spending: ...
    def usage(self, elapsed: float) -> Usage: ...


@dataclass(slots=True)
class _Record:
    """Ein Durchlauf, so weit er aufgeschrieben ist."""

    stretches: dict[str, list[Stretch]] = field(default_factory=dict[str, list[Stretch]])
    """Je Projekt."""
    said: list[Said] = field(default_factory=list[Said])
    marks: dict[tuple[str, str, str], Mark] = field(
        default_factory=dict[tuple[str, str, str], Mark]
    )
    names: dict[str, str] = field(default_factory=dict[str, str])
    minutes: list[datetime] = field(default_factory=list[datetime])
    """Wann das Büro offen war, auch ohne jemanden darin."""


class DemoDays(Daybook):
    def __init__(
        self,
        script: ScriptedDay,
        elapsed: Callable[[], float],
        say: Say,
        fit: Callable[[float], Fit],
    ) -> None:
        self._fit = fit
        self._script = script
        self._elapsed = elapsed
        self._say = say
        self._finished: dict[int, _Record] = {}
        """Durchläufe, die vorbei sind. An ihnen ändert sich nichts mehr."""
        self._writing = Lock()
        """Die Seite fragt mehreres zugleich. Wer wartet, findet die Durchläufe fertig vor."""
        self._whole: dict[str, str] = {}
        """Je Nachricht, die schon jemand sah, ihr ganzer Text: So viel wie das Protokoll."""

    def day(self, offices: Offices, day: date) -> Day:
        here = self._script.time(0)
        begin = datetime.combine(day, datetime.min.time(), here.tzinfo)
        period = Period(begin, begin + timedelta(days=1))
        record = self._record((day - here.date()).days)
        first = min(-each.days_ago for each in self._script.past)
        return Day(
            period,
            tuple(
                ProjectDay(
                    office.folder,
                    tuple(record.stretches.get(office.folder, ())),
                    tuple(each for each in record.said if each.project == office.folder),
                    tuple(each for each in record.marks.values() if each.project == office.folder),
                )
                for office in offices
            ),
            recorded=recorded(
                (each for rows in record.stretches.values() for each in rows),
                record.minutes,
                period,
            ),
            first=self._script.time(first * self._script.duration),
            names=record.names,
        )

    def search(self, offices: Offices, words: str) -> Findings:
        folders, records = {office.folder for office in offices}, self._records()
        entries: list[Said | Mark] = [
            each for record in records for each in record.said if each.project in folders
        ]
        entries += _commits(records, folders)
        return matching(entries, words, FOUND, _names(records))

    def commits(self, offices: Offices, card: int) -> Findings:
        records = self._records()
        commits = _commits(records, {office.folder for office in offices})
        found = [each for each in commits if names_card(each.text, card)]
        found.sort(key=lambda mark: mark.at, reverse=True)
        return Findings(tuple(found), names=_names(records))

    def message(self, offices: Offices, message: str) -> Said | None:
        folders = {office.folder for office in offices}
        said = (each for number in self._numbers() for each in self._record(number).said)
        return next((each for each in said if each.id == message and each.project in folders), None)

    def whole(self, said: Said) -> str | None:
        return self._whole.get(said.id)

    def news(self, offices: Offices, since: datetime) -> News:
        projects = {*(office.folder for office in offices), WHOLE_PC}
        known: dict[tuple[str, str, str], Mark] = {}
        names: dict[str, str] = {}
        for number in self._numbers():
            record = self._record(number)
            names |= record.names
            # Was gestern schon fertig war, ist heute nicht neu.
            for key, mark in record.marks.items():
                if mark.again or key not in known:
                    known[key] = mark
        marks = (each for each in known.values() if each.project in projects and each.at >= since)
        return News(tuple(marks), names)

    def needs(self, office: Office, since: datetime) -> Needs:
        """Aus dem ganzen Tag des Drehbuchs, als wäre jeder der letzten Tage so gewesen."""
        roles: dict[str, str | None] = {}
        found: list[Footprint] = []
        for second in range(0, self._script.duration, _STEP):
            here = {each.id: each for each in self._script.people(second)}
            for row in self._script.usage(second).rows:
                person = here.get(row.session or "")
                if person and person.office == office.id:
                    roles[person.id] = person.role
                    found.append(Footprint(person.id, _STEP, row.load.ram_mb))
        return needs_of(found, roles)

    def spent(self, offices: Offices, since: datetime) -> Consumption | None:
        """Was vor dem Beginn des Drehbuchs liegt, zählt ganz zu heute."""
        now = self._elapsed()
        second = now % self._script.duration
        begin = self._script.time(now - second)
        gone = (since - begin) / (self._script.time(now) - begin) * second if second else 0
        doubts = self._fit(now).doubts or {}
        if any(too_small(doubts, office.id, (), since) for office in offices):
            return None
        until = self._today(offices, now)
        if gone <= 0:
            return until
        before = self._today(offices, now - second + min(gone, second))
        return Consumption(until.weighted - before.weighted, until.answers - before.answers)

    def _today(self, offices: Offices, elapsed: float) -> Consumption:
        spending = self._script.spending(elapsed).offices
        return total(
            each for office in offices for each in spending[office.id].today.sessions.values()
        )

    def _numbers(self) -> Iterable[int]:
        """Alle Durchläufe, von denen es etwas gibt. 0 ist der Tag, an dem sie begann."""
        yield from sorted(-each.days_ago for each in self._script.past)
        yield from range(int(self._elapsed() // self._script.duration) + 1)

    def _records(self) -> list[_Record]:
        """Je Frage nur einmal: Der heutige Durchlauf entsteht jedes Mal neu, und das kostet rund
        150 Millisekunden, auf einem überlasteten Rechner Sekunden."""
        return [self._record(number) for number in self._numbers()]

    def _record(self, number: int) -> _Record:
        if number not in self._numbers():
            return _Record()
        with self._writing:
            return self._kept(number)

    def _kept(self, number: int) -> _Record:
        if number in self._finished:
            return self._finished[number]
        duration, now = self._script.duration, self._elapsed()
        until = min(duration - 1, int(now - number * duration))
        record = self._written(number, until)
        if now >= (number + 1) * duration:
            self._finished[number] = record
        return record

    def _written(self, number: int, until: int) -> _Record:
        shut = [
            span for each in self._script.past if -each.days_ago == number for span in each.shut
        ]
        seconds = [
            second
            for second in range(until + 1)
            if not any(begin <= second < end for begin, end in shut)
        ]
        record, start = _Record(), number * self._script.duration
        record.minutes = [self._script.time(start + second) for second in seconds]
        counted: dict[str, int] = {}
        there, changes = frozenset(seconds), self._script.changes(number)
        for second in seconds:
            goes_on = second - 1 in there
            # Ein Blick kostet einige Millisekunden, und ein Tag hat hunderte Sekunden. Der letzte
            # vor einer Lücke zählt immer: So lange war noch jemand da.
            if goes_on and second + 1 in there and second not in changes:
                continue
            events = self._script.events(*_last(start + second)) if goes_on else ()
            state = self._state(start + second)
            _write(record, state, events, counted, self._say, goes_on=goes_on)
            self._whole |= {
                _said(event, office.office.folder).id: event.text
                for office in state.offices
                for event in events
                if isinstance(event, Message) and event.office == office.office.id
            }
        return record

    def _state(self, elapsed: float) -> State:
        script = self._script
        readings = Readings(
            offices=script.offices(elapsed),
            people=script.people(elapsed),
            teams=script.teams(elapsed),
            boards=script.boards(elapsed),
            alerts=tuple(script.all_alerts(elapsed)),
            checkouts=script.checkouts(elapsed),
            fit=self._fit(elapsed),
        )
        return assemble(script.time(elapsed), readings, ())


def _commits(records: Iterable[_Record], folders: Collection[str]) -> list[Mark]:
    return [
        each
        for record in records
        for each in record.marks.values()
        if each.project in folders and each.kind is MarkKind.COMMIT
    ]


def _names(records: Iterable[_Record]) -> dict[str, str]:
    return {person: name for record in records for person, name in record.names.items()}


def _last(elapsed: float) -> tuple[float, float]:
    return elapsed - 1, elapsed


def _write(
    record: _Record,
    state: State,
    events: Sequence[Event],
    counted: dict[str, int],
    say: Say,
    goes_on: bool,
) -> None:
    folders = {each.office.id: each.office.folder for each in state.offices}
    for office in state.offices:
        rows = record.stretches.setdefault(office.office.folder, [])
        for person in (member.person for member in office.members):
            record.names[person.id] = person.name
            _stretch(rows, person.id, person.condition.value, state.at, goes_on)
            if counted.get(person.id, person.compactions) < person.compactions:
                text = str(person.compactions)
                key = f"{person.id} {state.at.isoformat()}"
                kind = MarkKind.COMPACTION
                mark = Mark(state.at, office.office.folder, kind, key, person.id, text)
                record.marks[mark.project, kind.value, key] = mark
            counted[person.id] = person.compactions
    for event in events:
        if isinstance(event, Message) and event.office in folders:
            record.said.append(_said(event, folders[event.office]))
    for mark in marks(state, events, say):
        known = record.marks.get((mark.project, mark.kind.value, mark.key))
        record.marks[mark.project, mark.kind.value, mark.key] = (
            known.seen_again(mark) if known else mark
        )


def _said(message: Message, project: str) -> Said:
    start = beginning(message.text)
    return Said(message.at, project, message.sender, message.recipient, start)


def _stretch(rows: list[Stretch], person: str, condition: str, at: datetime, goes_on: bool) -> None:
    """Verlängert, was die Person zuletzt tat, bis jetzt. Wechselt es, beginnt etwas Neues."""
    last = next(
        (index for index in reversed(range(len(rows))) if rows[index].person == person), None
    )
    if last is not None and goes_on:
        rows[last] = replace(rows[last], end=at)
        if rows[last].condition == condition:
            return
    rows.append(Stretch(person, condition, at, at))
