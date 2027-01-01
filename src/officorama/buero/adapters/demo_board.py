"""Das Board der Vorführung liegt nur im Speicher und gilt, bis das Programm endet. Der Nutzer
ändert es, und was im Drehbuch fertig wird, wird es auch hier."""

from collections import defaultdict
from collections.abc import Callable, Collection, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from operator import itemgetter
from threading import RLock

from officorama.board.application.board import Arrangement, Board
from officorama.board.application.counting import Counting
from officorama.board.application.knowledge import pin
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, OnlyIf, Question, Texts, Verdict
from officorama.board.domain.commission import Commission
from officorama.board.domain.guidelines import Guideline, Heard, Pace
from officorama.board.domain.history import ALSO_LAID_ASIDE, OFFICE, Entry, What, last_move
from officorama.board.domain.insight import Insight
from officorama.board.domain.knowledge import replaced
from officorama.board.domain.measuring import Figures
from officorama.board.domain.meetings import Conclusion, Meeting, Stage
from officorama.board.domain.observations import (
    Closing,
    Observation,
    Reached,
    Voice,
    next_number,
)
from officorama.board.domain.recurring import Recurring, Schedule, Wanted
from officorama.board.domain.reforms import Hint, LeftOut, OwnCase, Reform, ReformDraft
from officorama.board.domain.refusals import RefusedError
from officorama.board.domain.roster import Roster
from officorama.board.domain.rule import Decided, Decision, Rule
from officorama.board.domain.rules import QuestionDraft, held_by
from officorama.board.domain.tally import Tally
from officorama.buero.adapters.demo_branches import evidence_of, handed_in
from officorama.buero.adapters.demo_script import (
    Script,
    ScriptBoard,
    ScriptCard,
    ScriptCardQuestion,
    ScriptCommission,
    ScriptGuideline,
    ScriptKnowledge,
    ScriptMeasured,
    ScriptMove,
    ScriptObservation,
    ScriptOffice,
    ScriptRecurring,
    ScriptReform,
    Step,
)
from officorama.buero.adapters.demo_script import What as Happens
from officorama.buero.application.taking_over import origin_of
from officorama.buero.domain.dispatch import AT_ONCE
from officorama.buero.domain.rhythm import Rhythm
from officorama.shared.roles import EXAMINER

THINKS = timedelta(minutes=40)
"""So lange überlegt die Leitung in der Vorführung, im Zeitraffer 40 Sekunden."""


class _Sheet:
    def __init__(self) -> None:
        self.cards: dict[int, Card] = {}
        self.questions: dict[int, Question] = {}
        self.insights: dict[int, Insight] = {}
        self.log: list[Entry] = []
        self.known_reforms: dict[int, Reform] = {}
        self.known_figures: dict[int, Figures] = {}
        self.known_observations: dict[int, Observation] = {}
        self.known_meetings: dict[int, Meeting] = {}
        self.known_commissions: dict[int, Commission] = {}
        self.known_roles: Roster = ()
        self.known_guidelines: dict[int, Guideline] = {}
        self.known_heard: dict[str, Heard] = {}
        self.known_pace: Pace | None = None
        self.known_lead_decides = False
        self.known_recurring: dict[int, Recurring] = {}

    def copy(self) -> _Sheet:
        other = _Sheet()
        other.cards |= self.cards
        other.questions |= self.questions
        other.insights |= self.insights
        other.log += self.log
        other.known_reforms |= self.known_reforms
        other.known_figures |= self.known_figures
        other.known_observations |= self.known_observations
        other.known_meetings |= self.known_meetings
        other.known_commissions |= self.known_commissions
        other.known_roles = self.known_roles
        other.known_guidelines |= self.known_guidelines
        other.known_heard |= self.known_heard
        other.known_pace = self.known_pace
        other.known_lead_decides = self.known_lead_decides
        other.known_recurring |= self.known_recurring
        return other

    def contents(self) -> Contents:
        return self.as_left().hiding(self.laid_aside())

    def laid_aside(self) -> Collection[int]:
        last = last_move(self.entries(OFFICE))
        if last is None or last.what is not What.MOVED_OUT:
            return frozenset()
        later = self.log[self.log.index(last) :]
        since = {entry.number for entry in later if entry.what not in ALSO_LAID_ASIDE}
        return (self.cards.keys() | self.questions.keys()) - since

    def as_left(self) -> Contents:
        return Contents(dict(self.cards), dict(self.questions), dict(self.insights))

    def save_cards(self, cards: Iterable[Card]) -> None:
        self.cards |= {card.number: card for card in cards}

    def save_question(self, question: Question) -> None:
        self.questions[question.number] = question

    def save_insights(self, insights: Iterable[Insight]) -> None:
        self.insights |= {insight.number: insight for insight in insights}

    def add(self, entry: Entry) -> None:
        self.log.append(entry)

    def latest(self, what: What) -> Sequence[Entry]:
        return [entry for entry in self.log if entry.what is what]

    def every(self, whats: Collection[What]) -> Sequence[Entry]:
        return [entry for entry in self.log if entry.what in whats]

    def last_change(self, besides: Collection[What]) -> int:
        places = (place for place, entry in enumerate(self.log, 1) if entry.what not in besides)
        return max(places, default=0)

    def entries(self, number: int) -> Sequence[Entry]:
        here = [entry for entry in self.log if entry.number == number]
        return sorted(here, key=lambda entry: entry.at)

    def reforms(self) -> Sequence[Reform]:
        return [reform for _, reform in sorted(self.known_reforms.items())]

    def save_reform(self, reform: Reform) -> None:
        self.known_reforms[reform.number] = reform

    def figures(self) -> Mapping[int, Figures]:
        return dict(self.known_figures)

    def save_figures(self, number: int, figures: Figures) -> None:
        self.known_figures[number] = figures

    def roster(self) -> Roster:
        return self.known_roles

    def save_roster(self, roster: Roster) -> None:
        self.known_roles = roster

    def guidelines(self) -> Sequence[Guideline]:
        return [each for _, each in sorted(self.known_guidelines.items())]

    def save_guidelines(self, guidelines: Iterable[Guideline]) -> None:
        self.known_guidelines |= {each.number: each for each in guidelines}

    def heard(self) -> Mapping[str, Heard]:
        return dict(self.known_heard)

    def save_heard(self, person: str, heard: Heard) -> None:
        self.known_heard[person] = heard

    def forget_heard(self) -> None:
        self.known_heard.clear()

    def pace(self) -> Pace | None:
        return self.known_pace

    def save_pace(self, pace: Pace) -> None:
        self.known_pace = pace

    def lead_decides(self) -> bool:
        return self.known_lead_decides

    def save_lead_decides(self, decides: bool) -> None:
        self.known_lead_decides = decides

    def recurring(self) -> Sequence[Recurring]:
        return [each for _, each in sorted(self.known_recurring.items())]

    def save_recurring(self, recurring: Iterable[Recurring]) -> None:
        self.known_recurring |= {each.number: each for each in recurring}

    def remove_recurring(self, number: int) -> None:
        del self.known_recurring[number]

    def rename_in_handovers(self, names: Mapping[str, str]) -> None:
        self.log = [_from_renamed(entry, names) for entry in self.log]

    def commissions(self) -> Sequence[Commission]:
        return [each for _, each in sorted(self.known_commissions.items())]

    def save_commissions(self, commissions: Iterable[Commission]) -> None:
        self.known_commissions |= {each.number: each for each in commissions}

    def meetings(self) -> Sequence[Meeting]:
        return [each for _, each in sorted(self.known_meetings.items())]

    def save_meeting(self, meeting: Meeting) -> None:
        self.known_meetings[meeting.number] = meeting

    def observations(self) -> Sequence[Observation]:
        return [each for _, each in sorted(self.known_observations.items())]

    def save_observations(self, observations: Iterable[Observation]) -> None:
        self.known_observations |= {each.number: each for each in observations}


class DemoBoard:
    """Dasselbe wie `Store`. Zurücknehmen muss es nichts: Jeder Schritt prüft, bevor er schreibt."""

    def __init__(self) -> None:
        self._sheets: defaultdict[str, _Sheet] = defaultdict(_Sheet)
        self._lock = RLock()

    @contextmanager
    def changing(self, office: str) -> Generator[_Sheet]:
        with self._lock:
            yield self._sheets[office]

    @contextmanager
    def reading(self, office: str) -> Generator[_Sheet]:
        with self._lock:
            yield self._sheets.get(office) or _Sheet()

    def copy(self) -> DemoBoard:
        other = DemoBoard()
        with self._lock:
            for office, sheet in self._sheets.items():
                other._sheets[office] = sheet.copy()
        return other

    def become(self, other: DemoBoard) -> None:
        with self._lock:
            self._sheets = other.copy()._sheets

    def changes(self) -> Mapping[str, int]:
        with self._lock:
            return {office: len(sheet.log) for office, sheet in self._sheets.items() if sheet.log}


def filled_board(script: Script) -> DemoBoard:
    """Mit dem, was am Anfang des Tages daran hängt."""
    store = DemoBoard()
    for office in script.offices:
        for row in office.handovers:
            hours, actor = row.hours_ago, _actor(office, row.who)
            board = Board(store, partial(_ago, script, hours))
            board.hand_over(office.id, None, row.text, actor)
        if office.board is None:
            continue
        with store.changing(office.id) as sheet:
            for place, row in enumerate(office.board.cards):
                sheet.save_cards((_card(office, row, place),))
                if row.measured:
                    _look_back(sheet, script, office, row, row.measured)
                else:
                    who = _actor(office, row.author) if row.author else USER
                    sheet.add(Entry(row.number, script.begin, who, What.CREATED))
                for comment in row.comments:
                    author = _actor(office, comment.author)
                    entry = Entry(row.number, script.begin, author, What.COMMENTED, comment.text)
                    sheet.add(entry)
                if row.handover and row.builder:
                    who = _actor(office, row.builder)
                    sheet.add(Entry(row.number, script.begin, who, What.HANDED_OVER, row.handover))
            for row in office.board.questions:
                if row.since:
                    continue
                author = _actor(office, row.author)
                sheet.save_question(
                    Question(
                        number=row.number,
                        text=row.text,
                        background=row.background,
                        answers=row.answers,
                        recommendation=row.recommendation,
                        asked_by=author,
                        asked_at=script.begin,
                        card=row.card,
                    )
                )
                sheet.add(Entry(row.number, script.begin, author, What.ASKED))
            _add_commissions(sheet, script, office.board.commissions)
            _add_knowledge(sheet, script, office, office.board)
            _add_reforms(sheet, script, office, office.board.reforms)
        _add_guidelines(store, script, office, office.board.guidelines)
        _add_recurring(store, script, office, office.board.recurring)
    return store


def _add_commissions(sheet: _Sheet, script: Script, rows: Iterable[ScriptCommission]) -> None:
    for number, row in enumerate(rows, 1):
        at = _ago(script, row.hours_ago)
        sheet.save_commissions((Commission(number, row.text, at, split=row.split),))
        sheet.save_cards([replace(sheet.cards[each], commission=number) for each in row.cards])
        sheet.add(Entry(OFFICE, at, USER, What.COMMISSIONED, str(number)))


def _add_knowledge(sheet: _Sheet, script: Script, office: ScriptOffice, board: ScriptBoard) -> None:
    for insight in board.insights:
        if not insight.since:
            _pin(sheet, office, insight, script.begin)
    for observation in board.observations:
        if not observation.since:
            _notice(sheet, office, observation, script.begin)


def _add_guidelines(
    store: DemoBoard, script: Script, office: ScriptOffice, rows: Iterable[ScriptGuideline]
) -> None:
    """Alle, die da sind, haben sie schon in ihrem Einstieg gelesen."""
    for row in rows:
        if not row.since:
            board = Board(store, partial(_ago, script, row.hours_ago))
            _guide(board, office, row)
    board = Board(store, lambda: script.begin)
    board.guidelines.set_pace(office.id, Pace(on=False, at_once=AT_ONCE))
    for key in office.people:
        has_read_the_rules(board, office.id, _actor(office, key))


def _add_recurring(
    store: DemoBoard, script: Script, office: ScriptOffice, rows: Iterable[ScriptRecurring]
) -> None:
    """Fällig wird im Lauf des Tages keine: Er beginnt immer wieder von vorn."""
    for row in rows:
        cards = Board(store, partial(_ago, script, row.hours_ago)).recurring
        schedule = Schedule(row.every, row.day, row.at)
        wanted = Wanted(row.title, schedule, row.description, role=row.role)
        new = cards.add(office.id, wanted)
        seen = schedule.latest(script.begin)
        with store.changing(office.id) as sheet:
            sheet.save_recurring((replace(new, seen=seen, card=row.card, paused=row.paused),))


def _guide(board: Board, office: ScriptOffice, row: ScriptGuideline) -> None:
    by = _actor(office, row.author) if row.author else USER
    board.guidelines.add(office.id, row.text, row.roles, by)


def has_read_the_rules(board: Board, office: str, actor: Actor) -> None:
    """Wie aus einem Einstieg, den es in der Vorführung nicht gibt."""
    book = board.guidelines.look(office)
    pace = book.pace if actor.leads else None
    board.guidelines.begun_by(office, actor, book.for_(actor), pace, afresh=True)


def _add_reforms(
    sheet: _Sheet, script: Script, office: ScriptOffice, rows: Iterable[ScriptReform]
) -> None:
    for number, row in enumerate(rows, 1):
        reform = _reform(script, office, number, row)
        sheet.save_reform(reform)
        since = reform.since or script.begin
        sheet.add(Entry(OFFICE, since, reform.by, What.REFORMED, str(number)))


def _look_back(
    sheet: _Sheet, script: Script, office: ScriptOffice, row: ScriptCard, measured: ScriptMeasured
) -> None:
    """Der Weg einer Karte, die schon vor dem letzten Rückblick fertig war."""
    builder = _actor(office, row.builder or "")
    # Eine frühere Sitzung: Die von heute hat noch nichts abgegeben.
    earlier = replace(builder, id=f"{builder.id}-frueher")
    lead = _lead(office)
    steps = [
        (measured.taken + 2, USER, What.CREATED),
        (measured.taken + 1, lead, What.PLANNED),
        (measured.taken, earlier, What.TAKEN),
        (measured.submitted, earlier, What.SUBMITTED),
        (measured.done, lead, What.APPROVED),
    ]
    if measured.reopened is not None:
        steps += [
            (measured.reopened + 1, earlier, What.SUBMITTED),
            (measured.reopened, lead, What.REOPENED),
            (measured.reopened - 0.5, earlier, What.TAKEN),
        ]
    for hours, who, what in sorted(steps, key=lambda step: -step[0]):
        sheet.add(Entry(row.number, _ago(script, hours), who, what))
    figures = Figures(
        _ago(script, measured.done),
        held=measured.held,
        messages=measured.messages,
        spent=row.answers * script.answer.weighted,
        read=measured.read,
    )
    sheet.save_figures(row.number, figures)


def _ago(script: Script, hours: float) -> datetime:
    return script.begin - timedelta(hours=hours)


def _reform(script: Script, office: ScriptOffice, number: int, row: ScriptReform) -> Reform:
    author, since = _actor(office, row.author), _ago(script, row.hours_ago)
    cases = [(case, True) for case in row.before] + [(case, False) for case in row.after]
    return Reform(
        number=number,
        change=row.change,
        by=author,
        since=since,
        measure=row.measure,
        own=row.own,
        per=row.per,
        enough=row.enough,
        occasions=tuple(
            OwnCase(case.text, case.value, _ago(script, case.hours_ago), before)
            for case, before in cases
        ),
        left_out=tuple(
            LeftOut(place, case.left_out, author, _ago(script, case.hours_ago))
            for place, (case, _) in enumerate(cases, 1)
            if case.left_out
        ),
        hints=tuple(Hint(text, author, since) for text in row.hints),
    )


def hand_over(board: Board, office: str, actor: Actor, text: str) -> None:
    """An jede Karte, die er hat, sonst für seine Rolle."""
    held = held_by(board.look(office).contents, actor.id)
    for number in [card.number for card in held] or [None]:
        board.hand_over(office, number, text, actor)


def conclude(board: Board, script: Script, office: str, actor: Actor) -> None:
    """Das Ergebnis des Meetings, das gerade läuft. In einem Büro, für das nichts im Drehbuch steht,
    trägt niemand etwas ein."""
    row = next((each.meeting for each in script.offices if each.id == office), None)
    if row is None:
        return
    known = {each.number for each in board.observing.every(office) if each.is_open}
    result = Conclusion(row.summary, row.conflicts, row.verdict)
    proposing = replace(
        result,
        change=ReformDraft(row.proposal.change, measure=row.proposal.measure),
        roles=row.proposal.roles,
        sources=tuple(number for number in row.proposal.sources if number in known),
    )
    for wanted in (proposing, result):
        # Schlug sie schon ein Meeting vor, bleibt es bei der Zusammenfassung.
        with suppress(RefusedError):
            held, _ = board.meetings.conclude(office, wanted, (), actor)
            board.meetings.record(office, held.number, row.answers * script.answer.weighted)
            return


def hold_earlier_meetings(store: DemoBoard, script: Script) -> None:
    """Als hätte das Büro schon vor diesem Tag am Board getagt."""
    for office in script.offices:
        chair = Actor(f"{office.id}-pruefer-frueher", EXAMINER, EXAMINER)
        with store.changing(office.id) as sheet:
            for number, row in enumerate(office.earlier_meetings, 1):
                begun = _ago(script, row.hours_ago)
                reform = None
                if row.proposal:
                    reform = max(sheet.known_reforms, default=0) + 1
                    rule = Rule(number, row.standing, measured=True, decided=Decided(USER, begun))
                    known = _reform(script, office, reform, row.proposal)
                    sheet.save_reform(replace(known, rule=rule))
                sheet.save_meeting(
                    Meeting(
                        number,
                        begun,
                        Stage.HELD,
                        ended=begun + timedelta(minutes=4),
                        moderator=chair,
                        summary=row.summary,
                        reform=reform,
                        rhythm=Rhythm.EVENING,
                        measured=True,
                        spent=row.answers and row.answers * script.answer.weighted,
                    )
                )
                sheet.add(Entry(OFFICE, begun, chair, What.MEETING, str(number)))


def decide_as_lead(board: Board, office: str, actor: Actor, now: datetime) -> None:
    """Überlässt der Nutzer es ihr, sagt die Leitung nach einer Weile ja. Bis dahin kann er ihr
    zuvorkommen."""
    waiting = board.meetings.for_lead(office)
    if waiting is None or waiting.since is None or now - waiting.since < THINKS:
        return
    with suppress(RefusedError):  # Eben war der Nutzer schneller.
        board.meetings.decide(office, waiting.number, Decision.CONFIRM, actor)


def take_card(board: Board, office: str, actor: Actor, number: int) -> None:
    """Hat sie inzwischen jemand anderes, macht er ohne sie weiter."""
    with suppress(RefusedError):
        board.take(office, number, actor)


class ScriptedBoards:
    """Wie das Board ohne den Nutzer aussähe, für den Verlauf, und was das Drehbuch daran tut."""

    def __init__(self, script: Script, time: Callable[[float], datetime]) -> None:
        self._script = script
        self._time = time
        store = filled_board(script)
        counting = Counting(store)
        self._stages = [(-1, counting.tallies())]
        for second, happen in sorted((*self._happenings(), *self._handings()), key=itemgetter(0)):
            happen(store)
            self._stages.append((second, counting.tallies()))

    def at(self, elapsed: float) -> Mapping[str, Tally]:
        """Jeder Tag beginnt wieder am Anfang."""
        second = elapsed % self._script.duration
        tallies = [tallies for since, tallies in self._stages if since <= second][-1]
        later = self._time(elapsed - second) - self._time(0)
        return {
            office: replace(
                tally, handed=tuple(replace(each, at=each.at + later) for each in tally.handed)
            )
            for office, tally in tallies.items()
        }

    def play(self, store: DemoBoard, after: float, until: float) -> None:
        """Nur am ersten Tag: Danach ist es schon geschehen. Übergaben fehlen hier. Die gibt es
        jeden Tag, und nur, wenn der Nutzer die Person nicht vorher nach Hause schickt."""
        for second, happen in self._happenings():
            if after < second <= until:
                happen(store)

    def _happenings(self) -> list[tuple[int, Callable[[DemoBoard], None]]]:
        found = list[tuple[int, Callable[[DemoBoard], None]]]()
        for office in self._script.offices:
            if office.board is None:
                continue
            found += (
                (step.second, partial(self._finish, office=office, step=step))
                for step in office.steps
                if step.what is Happens.FINISHES
            )
            found += (
                (row.since, partial(self._note, office=office, row=row))
                for row in office.board.insights
                if row.since
            )
            found += (
                (row.since, partial(self._ask, office=office, row=row))
                for row in office.board.questions
                if row.since
            )
            found += (
                (row.since, partial(self._drop, office=office, row=row))
                for row in office.board.observations
                if row.since
            )
            found += (
                (row.since, partial(self._suggest, office=office, row=row))
                for row in office.board.guidelines
                if row.since
            )
            found += (
                (row.since, partial(self._move, office=office, row=row))
                for row in office.board.moves
            )
        return sorted(found, key=itemgetter(0))

    def _handings(self) -> Iterable[tuple[int, Callable[[DemoBoard], None]]]:
        for office in self._script.offices:
            for step in office.steps:
                if step.handover:
                    yield step.second, partial(self._hand_over, office=office, step=step)

    def _hand_over(self, store: DemoBoard, office: ScriptOffice, step: Step) -> None:
        board = Board(store, lambda: self._time(step.second))
        hand_over(board, office.id, _actor(office, step.who), step.handover)

    def _move(self, store: DemoBoard, office: ScriptOffice, row: ScriptMove) -> None:
        board, who = Board(store, lambda: self._time(row.since)), _actor(office, row.who)
        # Auch hier gilt, was der Nutzer inzwischen anders entschied.
        with suppress(RefusedError):
            if row.column is Column.CHECKING:
                evidence = row.evidence and evidence_of("", row.evidence)
                board.submit(office.id, row.number, who, evidence=evidence)
            elif row.column is Column.DONE:
                board.approve(office.id, row.number, who)
            else:
                wishes = Arrangement(column=row.column, needs=row.needs, reason=row.reason)
                board.arrange(office.id, row.number, wishes, who)

    def _ask(self, store: DemoBoard, office: ScriptOffice, row: ScriptCardQuestion) -> None:
        board = Board(store, lambda: self._time(row.since))
        draft = QuestionDraft(
            row.text, row.answers, row.recommendation, row.background, card=row.card
        )
        # Vielleicht hat der Nutzer ihre Karte inzwischen ausgeblendet.
        with suppress(RefusedError):
            board.ask(office.id, draft, _actor(office, row.author))

    def _drop(self, store: DemoBoard, office: ScriptOffice, row: ScriptObservation) -> None:
        with store.changing(office.id) as sheet:
            # Diese Nummer hat vielleicht schon ein Beitrag des Nutzers.
            number = max(row.number, next_number(sheet.observations()))
            new = row.model_copy(update={"number": number})
            _notice(sheet, office, new, self._time(row.since))

    def _suggest(self, store: DemoBoard, office: ScriptOffice, row: ScriptGuideline) -> None:
        # Vielleicht hat der Nutzer dieselbe inzwischen selbst angelegt.
        with suppress(RefusedError):
            _guide(Board(store, lambda: self._time(row.since)), office, row)

    def _note(self, store: DemoBoard, office: ScriptOffice, row: ScriptKnowledge) -> None:
        with store.changing(office.id) as sheet:
            _pin(sheet, office, row, self._time(row.since))

    def _finish(self, store: DemoBoard, office: ScriptOffice, step: Step) -> None:
        board, number = Board(store, lambda: self._time(step.second)), int(step.task)
        # Hat der Nutzer die Karte inzwischen woanders hingelegt, bleibt sie dort.
        with suppress(RefusedError):
            board.submit(office.id, number, _actor(office, step.who))
            board.approve(office.id, number, _lead(office))


def _from_renamed(entry: Entry, names: Mapping[str, str]) -> Entry:
    name = names.get((entry.who.role or "").casefold())
    if entry.what is not What.HANDED_OVER or name is None:
        return entry
    return replace(entry, who=replace(entry.who, role=name))


def _lead(office: ScriptOffice) -> Actor:
    return next(actor for key in office.people if (actor := _actor(office, key)).leads)


def _pin(sheet: _Sheet, office: ScriptOffice, row: ScriptKnowledge, now: datetime) -> None:
    by, at = _actor(office, row.author) if row.author else USER, now - timedelta(days=row.days)
    insight = Insight(
        number=row.number,
        kind=row.kind,
        title=row.title,
        text=row.text,
        by=by,
        at=at,
        read=now - timedelta(days=row.unread),
        reason=row.reason,
        proof=row.proof,
        roles=row.roles,
        proposed=row.proposed,
        origin=origin_of(row.kind, row.title) if row.on_file else "",
    )
    old = [] if row.replaces is None else [replaced(sheet.insights[row.replaces], row.number, by)]
    pin(sheet, (insight, *old), by)


def _notice(sheet: _Sheet, office: ScriptOffice, row: ScriptObservation, now: datetime) -> None:
    def ago(hours: float) -> datetime:
        return now - timedelta(hours=hours)

    by, at = _actor(office, row.author), ago(row.hours_ago)
    observation = Observation(
        number=row.number,
        way=row.way,
        text=row.text,
        by=by,
        at=at,
        proof=row.proof,
        roles=row.roles,
        voices=tuple(
            Voice(_actor(office, each.author), ago(each.hours_ago), each.text, each.proof)
            for each in row.voices
        ),
        reached=tuple(
            Reached(actor.role or "", actor, at)
            for actor in (_actor(office, key) for key in row.reached)
        ),
        insight=row.insight,
        closed=Closing(_lead(office), at, row.closed) if row.closed else None,
    )
    sheet.save_observations((observation,))
    sheet.add(Entry(OFFICE, at, by, What.OBSERVED, str(row.number)))


def _card(office: ScriptOffice, row: ScriptCard, place: int) -> Card:
    builder = _actor(office, row.builder) if row.builder else None
    handed = handed_in(office, row.branch) if row.branch else None
    tip = handed.tip.commit if handed and handed.tip else ""
    card = Card(
        number=row.number,
        texts=Texts(
            row.title,
            row.description,
            row.done_when,
            row.files,
            row.needs,
            row.benefit,
            row.effort,
            row.first_step,
            tuple(OnlyIf(number, answers) for number, answers in row.only_if.items()),
        ),
        column=row.column,
        place=place,
        priority=row.priority,
        meant_for=Meant(row.role) if row.role else None,
        builders=(builder,) if builder else (),
        reopened=row.reopened or int(bool(row.measured and row.measured.reopened)),
        # Wie in `created`: Was der Nutzer selbst aufschrieb, ist ihm nicht neu.
        verdict=Verdict.LATER if row.column is Column.IDEAS and not row.author else None,
        handed_in=handed,
        evidence=row.evidence and evidence_of(tip, row.evidence),
    )
    return replace(card, holder=builder) if row.column is Column.RUNNING else card


def _actor(office: ScriptOffice, key: str) -> Actor:
    person = office.people[key]
    return Actor(f"{office.id}-{key}", person.name, person.role)
