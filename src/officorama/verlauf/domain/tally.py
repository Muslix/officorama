"""Zählt, was in einem Zeitraum in den Protokollen steht, Eintrag für Eintrag.

Was vor dem Zeitraum steht, zählt nicht, sagt aber, was in ihm weiterging: Eine Rückfrage vom
Freitag wartet am Montag noch. Was nach seinem Ende steht, zählt nie, sonst hinge die Zahl davon
ab, wann jemand fragt.

Regeln für Wiederholungen und Zusammenfassungen mitten in einer Aufgabe nach agentsview
(docs/vorbilder.md). Jeder Aufruf, jede Antwort und jede Nachricht zählt einmal, auch wenn sie in
mehreren Zeilen oder Protokollen steht. Es zählt die erste Stelle, an der sie steht.
"""

from collections import Counter, deque
from collections.abc import Hashable, Iterable
from dataclasses import dataclass, field
from datetime import datetime

from officorama.sitzungen.domain.events import (
    QUESTION,
    Answered,
    Compacted,
    EffortSet,
    Ending,
    Entry,
    MessageReceived,
    MessageSent,
    Spent,
    Titled,
    ToolFinished,
    ToolStarted,
    TurnEnded,
    UserWrote,
)
from officorama.sitzungen.domain.tokens import NAMELESS, Tokens, is_known, weighted
from officorama.verlauf.domain.directory import Directory
from officorama.verlauf.domain.failures import without_numbers
from officorama.verlauf.domain.messages import Message, Received, Sent, messages
from officorama.verlauf.domain.period import Period

REPEATED = 3
"""So oft derselbe Aufruf mit derselben Eingabe hintereinander ist eine Wiederholung."""
_CALLS_BEFORE = 10
_CALLS_AFTER = 5
_SAME_TOOLS = 2


@dataclass(slots=True)
class SessionCount:
    calls: int = 0
    failed: int = 0
    longest_failure: int = 0
    repeated: int = 0
    compactions: int = 0
    compactions_mid_task: int = 0
    corrected: int = 0
    interrupted: int = 0
    waited: float = 0.0
    """Sekunden, bis der Nutzer eine Rückfrage beantwortet hatte."""
    unanswered: int = 0
    waiting: float = 0.0
    """Sekunden, die Rückfragen am Ende des Zeitraums schon offen waren."""
    answers: int = 0
    tokens: Tokens = field(default_factory=Tokens)
    weighted: float = 0.0
    reread: float = 0.0
    """Was davon das neue Einlesen nach einer Zusammenfassung gekostet hat."""


@dataclass(frozen=True, slots=True)
class Counts:
    """Was die Protokolle über einen Zeitraum sagen."""

    sessions: dict[str, SessionCount]
    failures: Counter[str]
    messages: tuple[Message, ...]
    unknown_models: tuple[str, ...]


@dataclass(slots=True)
class _Answer:
    session: str
    model: str
    tokens: Tokens
    rereads: bool


class Tally:
    """Liest man Protokolle hinein, in der Reihenfolge des Archivs, zählt es einen Zeitraum aus."""

    def __init__(self, period: Period) -> None:
        self.period = period
        self.transcripts = 0
        """So viele Protokolle haben Einträge aus dem Zeitraum."""
        self.rows = 0
        self.sessions: dict[str, SessionCount] = {}
        self.failures: Counter[str] = Counter()
        self.started: set[str] = set()
        self.finished: set[str] = set()
        """Kennungen der Aufrufe."""
        self.earlier_answers: set[str] = set()
        self.answers: dict[str, _Answer] = {}
        self.open_questions: dict[str, tuple[str, datetime]] = {}
        """Am Ende ihres Protokolls ohne Antwort: Aufruf, Sitzung und seit wann."""
        self.sent: dict[str, Sent] = {}
        self.received: dict[Hashable, Received] = {}
        self.known: set[Hashable] = set()
        """Einträge ohne eigene Kennung, erkannt an ihrem Zeitpunkt."""

    def transcript(self, session: str, helper: str | None) -> TranscriptTally:
        return TranscriptTally(self, session, helper)

    def count(self, session: str) -> SessionCount:
        return self.sessions.setdefault(session, SessionCount())

    def counts(self, directory: Directory) -> Counts:
        models: set[str] = set()
        for session, asked in self.open_questions.values():
            count = self.count(session)
            count.unanswered += 1
            count.waiting += self.period.seconds_within(asked, self.period.end)
        for answer in self.answers.values():
            count = self.count(answer.session)
            count.answers += 1
            count.tokens += answer.tokens
            count.weighted += weighted(answer.model, answer.tokens)
            if answer.rereads:
                written = Tokens(
                    answer.tokens.input, answer.tokens.cache_write_5m, answer.tokens.cache_write_1h
                )
                count.reread += weighted(answer.model, written)
            if not is_known(answer.model):
                models.add(answer.model or NAMELESS)
        found = messages(self.sent.values(), self.received.values(), directory, self.period)
        return Counts(
            sessions=self.sessions,
            failures=self.failures,
            messages=found,
            unknown_models=tuple(sorted(models)),
        )


@dataclass(slots=True)
class _Compaction:
    before: frozenset[str]
    after: list[str]


class TranscriptTally:
    """Ein einzelnes Protokoll. Was „nacheinander“ heißt, gilt nur darin."""

    def __init__(self, tally: Tally, session: str, helper: str | None) -> None:
        self._tally = tally
        self._period = tally.period
        self._session = session
        self._helper = helper
        self._recent: deque[str] = deque(maxlen=_CALLS_BEFORE)
        self._compactions: list[_Compaction] = []
        self._last_call: tuple[str, int] | None = None
        self._times = 0
        self._failures = 0
        self._question: ToolStarted | None = None
        self._rereads = False
        self._stopped = False
        """Der Nutzer hat eben abgebrochen. Dazu schreibt Claude Code mehrere Zeilen."""

        self._in_period = False

    def add_row(self, row: Iterable[Entry]) -> None:
        in_period = False
        for entry in row:
            if isinstance(entry, Titled | EffortSet) or entry.at >= self._period.end:
                continue
            self._add(entry)
            in_period = in_period or entry.at in self._period
        self._tally.rows += in_period
        self._in_period = self._in_period or in_period

    def _add(self, entry: Entry) -> None:
        match entry:
            case ToolStarted():
                self._start(entry)
            case ToolFinished():
                self._finish(entry)
            case Spent():
                self._spend(entry)
            case Compacted():
                self._compact(entry)
            case MessageSent() | MessageReceived():
                self._note(entry)
            case UserWrote() | TurnEnded() | Answered():
                self._turn(entry)
            case _:  # `Woken`: Ein Hintergrundauftrag meldet sich, das zählt niemand.
                pass

    def close(self) -> None:
        for compaction in self._compactions:
            self._judge(compaction)
        if self._question:
            self._tally.open_questions[self._question.call] = self._session, self._question.at
        self._tally.transcripts += self._in_period

    def _count(self, at: datetime) -> SessionCount:
        """Was vor dem Zeitraum liegt, zählt ins Leere."""
        return self._tally.count(self._session) if at in self._period else SessionCount()

    def _is_new(self, entry: UserWrote | TurnEnded | Compacted, text: str = "") -> bool:
        key = (type(entry), entry.at, text)
        if key in self._tally.known:
            return False
        self._tally.known.add(key)
        return True

    def _note(self, message: MessageSent | MessageReceived) -> None:
        if isinstance(message, MessageReceived):
            key = (message.at, message.address, message.text)
            received = Received(
                message.at, self._session, message.name, message.address, message.text
            )
            self._tally.received.setdefault(key, received)
        elif message.text:  # sonst eine Meldung zwischen Programmen
            sent = Sent(message.at, self._session, message.to, message.text)
            self._tally.sent.setdefault(message.call, sent)

    def _turn(self, entry: UserWrote | TurnEnded | Answered) -> None:
        if isinstance(entry, Answered):
            if self._question and self._question.answer not in (None, entry.answer):
                self._question = None  # Aus einer beendeten Sitzung: Darauf wartet niemand.
            return
        if isinstance(entry, UserWrote):
            self._stopped = False
            if entry.meanwhile and self._is_new(entry, entry.text):
                self._count(entry.at).corrected += 1
            return
        self._answer_question(entry.at)
        if entry.ending is Ending.INTERRUPTED and self._is_new(entry):
            self._stop(entry.at)
            self._stopped = False

    def _start(self, call: ToolStarted) -> None:
        if call.call in self._tally.started:
            if self._question and self._question.call == call.call and call.answer:
                self._question = call  # Erst die zweite Zeile nennt die Antwort dazu.
            return
        self._tally.started.add(call.call)
        self._stopped = False
        count = self._count(call.at)
        count.calls += 1
        same = (call.tool, call.given)
        self._times = self._times + 1 if same == self._last_call else 1
        self._last_call = same
        if self._times == REPEATED:
            count.repeated += 1
        for compaction in self._compactions:
            compaction.after.append(call.tool)
        if self._compactions and len(self._compactions[0].after) == _CALLS_AFTER:
            self._judge(self._compactions.pop(0))
        self._recent.append(call.tool)
        if call.tool == QUESTION and self._helper is None:
            self._question = call

    def _finish(self, call: ToolFinished) -> None:
        if call.call in self._tally.finished:
            return
        self._tally.finished.add(call.call)
        if self._question and self._question.call == call.call:
            self._answer_question(call.at)
        # Ein Gespräch kann in einer Kopie weitergehen, und dort kommt die Antwort.
        if asked := self._tally.open_questions.pop(call.call, None):
            self._wait(*asked, call.at)
        if call.cancelled:
            self._stop(call.at)
            return
        if not call.failed:
            self._failures = 0
            return
        self._tally.sent.pop(call.call, None)  # Diese Nachricht kam nie an.
        if call.at in self._period:
            self._failures += 1
            count = self._count(call.at)
            count.failed += 1
            count.longest_failure = max(count.longest_failure, self._failures)
            self._tally.failures[without_numbers(call.error)] += 1

    def _answer_question(self, at: datetime) -> None:
        if self._question:
            self._wait(self._session, self._question.at, at)
            self._question = None

    def _wait(self, session: str, asked: datetime, answered: datetime) -> None:
        if waited := self._period.seconds_within(asked, answered):
            self._tally.count(session).waited += waited

    def _stop(self, at: datetime) -> None:
        if not self._stopped:
            self._count(at).interrupted += 1
        self._stopped = True

    def _spend(self, spent: Spent) -> None:
        if spent.answer in self._tally.earlier_answers:
            return
        if known := self._tally.answers.get(spent.answer):
            if spent.tokens.total > known.tokens.total:
                known.model, known.tokens = spent.model, spent.tokens
            return
        if spent.at in self._period:
            self._tally.answers[spent.answer] = _Answer(
                self._session, spent.model, spent.tokens, self._rereads
            )
        else:
            self._tally.earlier_answers.add(spent.answer)
        self._rereads = False

    def _compact(self, compacted: Compacted) -> None:
        if not self._is_new(compacted):
            return
        self._rereads = True
        if compacted.at in self._period:
            self._count(compacted.at).compactions += 1
            self._compactions.append(_Compaction(frozenset(self._recent), []))

    def _judge(self, compaction: _Compaction) -> None:
        """Mitten in einer Aufgabe: Danach geht es mit denselben Werkzeugen weiter wie davor."""
        if len(compaction.before.intersection(compaction.after)) >= _SAME_TOOLS:
            self._tally.count(self._session).compactions_mid_task += 1
