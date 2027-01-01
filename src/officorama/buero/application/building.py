"""Das laufende Gebäude: fragt jede Quelle in ihrem eigenen Takt und meldet Änderungen."""

import asyncio
import contextlib
import logging
import time
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Collection,
    Coroutine,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import cached_property, partial
from typing import Any

from officorama.board.domain.handing_over import orphaned
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.tally import Tally
from officorama.buero.application.announcing import Announcing
from officorama.buero.application.arriving import Arriving
from officorama.buero.application.attaching import Attaching
from officorama.buero.application.boards import Boards
from officorama.buero.application.branching import Branching
from officorama.buero.application.bringing import Bringing
from officorama.buero.application.casting import Casting
from officorama.buero.application.catching_up import CatchingUp
from officorama.buero.application.commands import Commands
from officorama.buero.application.commissioning import Commissioning
from officorama.buero.application.connecting import Connecting
from officorama.buero.application.continuing import Continuing
from officorama.buero.application.convening import Convening
from officorama.buero.application.day_ending import DayEnding
from officorama.buero.application.deciding import Deciding
from officorama.buero.application.diagnosing import Diagnosing
from officorama.buero.application.dispatching import Dispatching
from officorama.buero.application.distributing import Distributing
from officorama.buero.application.enlisting import Enlisting
from officorama.buero.application.entrusting import Entrusting
from officorama.buero.application.evening import Evenings
from officorama.buero.application.exhibiting import Exhibiting
from officorama.buero.application.first_steps import FirstSteps
from officorama.buero.application.founding import Founding
from officorama.buero.application.freshening import Freshening
from officorama.buero.application.guiding import Guiding
from officorama.buero.application.heralding import Heralding
from officorama.buero.application.joining import Joining
from officorama.buero.application.judging import Judging
from officorama.buero.application.mending import Mending
from officorama.buero.application.moving import Moving
from officorama.buero.application.mustering import Mustering
from officorama.buero.application.numbering import Numbering
from officorama.buero.application.patrolling import Patrolling
from officorama.buero.application.preferences import Preferences
from officorama.buero.application.queueing import Queueing
from officorama.buero.application.regating import Regating
from officorama.buero.application.rehoming import Rehoming
from officorama.buero.application.relieving import Relieving
from officorama.buero.application.replying import Replying
from officorama.buero.application.reviewing import Reviewing
from officorama.buero.application.rolebook import RoleBook
from officorama.buero.application.ruling import Ruling
from officorama.buero.application.scheduling import Scheduling
from officorama.buero.application.securing import Securing
from officorama.buero.application.showing import Showing
from officorama.buero.application.slimming import Slimming
from officorama.buero.application.speech import Speech
from officorama.buero.application.squadding import Squadding
from officorama.buero.application.starting import Starting
from officorama.buero.application.surveying import Surveying
from officorama.buero.application.templating import Templating
from officorama.buero.application.trailing import Trailing
from officorama.buero.application.versioning import Versioning
from officorama.buero.application.weighing import Weighing
from officorama.buero.domain.closing import in_doubt
from officorama.buero.domain.connection import Contact
from officorama.buero.domain.events import Event
from officorama.buero.domain.freshness import Mode
from officorama.buero.domain.helpers import Helper, Helpers
from officorama.buero.domain.load_hour import LoadHour, SharedMoment, shared
from officorama.buero.domain.orphans import present
from officorama.buero.domain.patrol import Patrol
from officorama.buero.domain.readings import Checkout, Office, Safety, Usage
from officorama.buero.domain.source_names import source_name
from officorama.buero.domain.spending import Spending
from officorama.buero.domain.state import (
    Pulse,
    Readings,
    SourceStatus,
    State,
    assemble,
    same_news,
)
from officorama.buero.domain.texts import whole_text
from officorama.buero.domain.unknown import masked
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import Source, SourceError, Sources
from officorama.buero.ports.witness import Witness
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.fit import Fit
from officorama.sitzungen.domain.talk import TalkPage
from officorama.team.domain.team import Team

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Pace:
    """Alle Zeiten in Sekunden."""

    publish: float = 0.5
    """Höchstens so oft geht ein Stand hinaus."""
    heartbeat: float = 10.0
    """Spätestens dann kommt der Stand auch ohne Änderung, damit die Uhr der Seite stimmt."""
    muster: float = 0.25
    """So oft sieht es nach, ob der Nächste aus einem festen Team starten kann."""
    dispatch: float = 1.0
    """So oft sieht es nach, ob jemand frei ist und eine Karte für ihn bereitliegt."""
    first_reading: float = 2.0
    """So lange wartet der Start auf die erste Lesung aller Quellen."""
    freshen: float = 5.0
    """So oft sieht das Büro nach, wer mit seiner Karte oder zum Feierabend fertig ist."""
    meeting: float = 90.0
    """So lange warten zum Feierabend höchstens alle, bis die Seite das Meeting vorgespielt hat."""
    media: float = 60.0
    """So oft sieht das Büro nach, was in den Mediatheken neu ist."""
    letters: float = 1.0
    """So oft sieht es nach, ob ankam, was der Nutzer dort beurteilt hat."""
    stalled: float = 30.0
    """So lange darf eine Lesung dauern, bevor die Quelle als ausgefallen gilt."""


BACKLOG = 100
"""So viele Meldungen darf eine Seite im Rückstand sein, dann wird sie getrennt und lädt neu."""


_HISTORY = "Verlauf"  # kein Text: So heißt die Quelle.


def _unexpected(error: Exception) -> Sentence:
    return sentence("source.unexpected", error=type(error).__name__)


class _Feed[T]:
    """Eine Quelle mit dem Letzten, was sie geliefert hat."""

    def __init__(
        self, source: Source[T], empty: T, keep: Callable[[datetime, T], None] | None = None
    ) -> None:
        self.value = empty
        self.answered = asyncio.Event()
        self.wanted = asyncio.Event()
        """Gesetzt, wenn die nächste Lesung nicht auf ihren Takt warten soll."""
        self._source = source
        self._keep = keep
        """Bekommt jede gelungene Lesung mit ihrer Zeit."""
        self._hint: str | Sentence | None = sentence("source.not_read")
        self.current = False
        """Die letzte Lesung gelang. Fehlt nur ein Teil, etwa eine Datei, zählt das auch."""
        self._last_good: datetime | None = None
        self._asked: float | None = None
        self._read: datetime | None = None
        self._seconds: float | None = None

    @property
    def interval(self) -> float:
        return self._source.interval

    @property
    def ever_read(self) -> bool:
        return self._last_good is not None

    async def read(self, now: Callable[[], datetime]) -> tuple[Event, ...]:
        begun = self._asked = time.monotonic()
        events: tuple[Event, ...] = ()
        current = False
        try:
            reading = await asyncio.to_thread(self._source.read)
        except SourceError as error:
            self._hint = error.hint
        except Exception as error:
            hint = _unexpected(error)
            if self._hint != hint:  # sonst füllt eine kaputte Quelle das Protokoll
                said = sentence("trouble.source", source=source_name(self._source.name))
                logger.exception("Quelle %s", self._source.name, extra={"said": said})
            self._hint = hint
        else:
            self.value, self._hint, self._last_good = reading.value, reading.hint, now()
            if self._keep:
                self._keep(self._last_good, reading.value)
            events, current = reading.events, True
        self._read, self._seconds = now(), time.monotonic() - begun
        self.current = current
        self._asked = None
        self.answered.set()
        return events

    def pulse(self, stalled: float) -> Pulse:
        return Pulse(self.status(stalled), self._read, self._seconds)

    def status(self, stalled: float) -> SourceStatus:
        """Aus jedem Thread: Auch der Feierabend sieht den ganzen Stand an."""
        hint, asked = self._hint, self._asked
        if asked is not None and time.monotonic() - asked > stalled:
            hint = sentence("source.silent")
        return SourceStatus(self._source.name, hint, self._last_good if hint else None)


def _load_hour(earlier: Iterable[tuple[datetime, Usage]]) -> LoadHour:
    """Beginnt mit dem, was schon vor dem Start gemessen war."""
    hour = LoadHour()
    for at, usage in earlier:
        hour.add(at, usage)
    return hour


class Building:
    def __init__(
        self,
        sources: Sources,
        now: Callable[[], datetime],
        pace: Pace | None = None,
        witness: Witness | None = None,
    ) -> None:
        self._now = now
        self._pace = pace or Pace()
        self._roles = sources.roles
        self._talks = sources.talks
        self._floor = sources.floor
        self._acknowledgements = sources.acknowledgements
        self._offices = _Feed(sources.offices, ())
        self._people = _Feed(sources.people, ())
        self._load_hour = _load_hour(sources.earlier)
        self._usage = _Feed(sources.usage, Usage(), keep=self._load_hour.add)
        self._teams = _Feed(sources.teams, dict[str, Team]())
        self._tallies = _Feed(sources.boards, dict[str, Tally]())
        self._spending = _Feed(sources.spending, Spending())
        self._limits = _Feed(sources.limits, None)
        self._alerts = _Feed(sources.alerts, ())
        self._checkouts = _Feed(sources.checkouts, dict[str, Checkout | None]())
        self._safety = _Feed(sources.safety, Safety())
        self._fit = _Feed(sources.fit, Fit(doubts=None))
        self._helpers = _Feed(sources.helpers, Helpers())
        self._witness = witness
        self._unrecorded: list[Event] = []
        self._record: SourceStatus | None = None
        """Ob das Mitschreiben klappt; `None`, solange niemand mitschreibt."""
        self._recorded_at: datetime | None = None
        self._events: list[Event] = []
        self._shown: State | None = None
        self._shown_at = 0.0
        self._listeners: set[asyncio.Queue[State | Event | None]] = set()
        self.surveying = Surveying(self._readings, sources.work, now) if sources.work else None
        self._equip(sources, now)

    def _equip(self, sources: Sources, now: Callable[[], datetime]) -> None:
        """Alles, was der Nutzer hier tun kann. Fehlt eine Quelle dafür, bleibt es `None`."""
        self.commands = Commands(
            sources.controls,
            lambda: self._offices.value,
            lambda: self._people.value,
            self._mute,
        )
        continuing = Continuing(sources.board, lambda: self._people.value)
        self.starting = Starting(
            sources.starts,
            lambda: self._offices.value,
            lambda: self._people.value,
            lambda: self._teams.value,
            now,
            sources.terminals,
            self._foresee,
            continuing,
        )
        self.mustering = Mustering(
            self.starting, lambda: self._offices.value, lambda: self._teams.value
        )
        self.squadding = (
            Squadding(
                sources.attachments,
                sources.daybook,
                self.starting,
                continuing,
                offices=lambda: self._offices.value,
                teams=lambda: self._teams.value,
                now=now,
                changed=self._offices.wanted.set,
            )
            if sources.attachments
            else None
        )
        self.templating = (
            Templating(
                sources.attachments,
                teams=lambda: self._teams.value,
                changed=self._offices.wanted.set,
            )
            if sources.attachments
            else None
        )
        self.terminals = sources.terminals
        self.relieving = (
            Relieving(
                sources.reliefs,
                self.commands,
                self.starting,
                lambda: assemble(now(), self._readings(), ()),
                now,
            )
            if sources.reliefs
            else None
        )
        self.replying = (
            Replying(sources.board, self.commands, self._readings, now) if sources.board else None
        )
        self.regating = (
            Regating(sources.board, self.commands, self._readings, now) if sources.board else None
        )
        self.boards = (
            Boards(
                sources.board,
                lambda: self._offices.value,
                self._tallies.wanted.set,
                self._answered(self.replying, self.regating),
                teams=lambda: self._teams.value,
                now=now,
                people=lambda: self._readings().people,
            )
            if sources.board and self.replying and self.regating
            else None
        )
        self.trailing = (
            Trailing(sources.git, self._readings, sources.steps) if sources.git else None
        )
        self.arriving = (
            Arriving(sources.git, sources.board, self._readings, now, sources.folders)
            if sources.git and sources.board
            else None
        )
        self.heralding = (
            Heralding(sources.git, self.trailing, self.commands, self._readings, now)
            if sources.git and self.trailing
            else None
        )
        self.dispatching, self.enlisting = self._handing_out(sources, now)
        self.rehoming, self.patrolling, self.mending = self._looking_after(sources, now)
        self.distributing = (
            Distributing(sources.board, self.commands, self._readings, now)
            if sources.board
            else None
        )
        self.ruling = (
            Ruling(sources.board, self.commands, self._readings, now) if sources.board else None
        )
        self.guiding = (
            Guiding(sources.board, self.commands, self._readings, now) if sources.board else None
        )
        self.entrusting = (
            Entrusting(sources.board, sources.attachments, self._readings, now)
            if sources.board and sources.attachments
            else None
        )
        self.scheduling = (
            Scheduling(sources.board.recurring, self._readings, now) if sources.board else None
        )
        self.securing = (
            Securing(sources.guard, lambda: self._offices.value, self._board_changed)
            if sources.guard
            else None
        )
        self.branching = (
            Branching(sources.git, self._readings, now, self._checkouts.wanted.set)
            if sources.git
            else None
        )
        self.catching_up = (
            CatchingUp(
                sources.git, self.branching, sources.board, self.commands, self._readings, now
            )
            if sources.git and sources.board and self.branching
            else None
        )
        self._contacts = sources.desks.latest if sources.desks else dict[str, Contact]
        self.connecting = (
            Connecting(
                sources.desks, sources.attachments, self._readings, now, self._offices.wanted.set
            )
            if sources.desks and sources.attachments
            else None
        )
        self.joining = (
            Joining(
                sources.merger,
                sources.board,
                self.branching,
                self.connecting,
                self._readings,
                now,
                self._merge_changed,
            )
            if sources.merger and sources.board and self.branching
            else None
        )
        self.queueing = (
            Queueing(
                self.joining,
                sources.board.landing,
                sources.attachments,
                self._readings,
                now,
                self.dispatch_changed,
            )
            if self.joining and sources.board and sources.attachments
            else None
        )
        self._resumed = asyncio.Event()
        """Was vor dem letzten Ende unterwegs war, ist aufgeräumt."""
        self.moving = (
            Moving(
                sources.board,
                sources.sheets,
                sources.guard,
                offices=lambda: self._offices.value,
                people=lambda: self._people.value,
                teams=lambda: self._teams.value,
                changed=self._source_changed,
                now=now,
            )
            if sources.board and sources.sheets and sources.guard
            else None
        )
        self.bringing = (
            Bringing(
                sources.board,
                sources.rule_files,
                offices=lambda: self._offices.value,
                teams=lambda: self._teams.value,
                changed=self._source_changed,
            )
            if sources.board and sources.rule_files
            else None
        )
        book = (
            RoleBook(sources.board.roles, sources.attachments)
            if sources.board and sources.attachments
            else None
        )
        self.founding = (
            Founding(
                sources.founder,
                book,
                offices=lambda: self._offices.value,
                teams=lambda: self._teams.value,
                changed=self._offices_changed,
                floor=sources.floor,
            )
            if sources.founder and book
            else None
        )
        self.casting = (
            Casting(
                sources.attachments,
                book,
                offices=lambda: self._offices.value,
                teams=lambda: self._teams.value,
                busy=self.starting.is_busy,
                told=Announcing(self.commands, self._readings).tell,
                changed=self._offices_changed,
            )
            if sources.attachments and book
            else None
        )
        self.slimming = (
            Slimming(
                sources.slimmer,
                sources.attachments,
                offices=lambda: self._offices.value,
                teams=lambda: self._teams.value,
                counted=lambda: self._spending.status(self._pace.stalled).ok,
                changed=self._offices.wanted.set,
            )
            if sources.slimmer and sources.attachments
            else None
        )
        self.showing = (
            Showing(
                sources.media,
                sources.attachments,
                offices=lambda: self._offices.value,
                people=lambda: self._people.value,
                teams=lambda: self._teams.value,
                checkouts=lambda: self._checkouts.value,
                changed=self._offices.wanted.set,
            )
            if sources.media and sources.attachments
            else None
        )
        self.exhibiting = (
            Exhibiting(sources.media, self.showing, self.boards)
            if sources.media and self.showing and self.boards
            else None
        )
        self.judging = (
            Judging(
                sources.media,
                sources.appraisals,
                self.showing,
                self.commands,
                offices=lambda: self._offices.value,
                people=lambda: self._people.value,
                now=now,
            )
            if sources.media and sources.appraisals and self.showing
            else None
        )
        self.reviewing = (
            Reviewing(sources.daybook, lambda: self._offices.value, self.state)
            if sources.daybook
            else None
        )
        self.speech = Speech(sources.language, self._language_changed)
        self.first_steps = (
            FirstSteps(sources.first_start, sources.demonstration, self.speech)
            if sources.first_start
            else None
        )
        self.preferences = self._preferences(sources)
        self.diagnosing = self._diagnosing(sources, now)
        self.versioning = (
            Versioning(sources.updating, self.starting, self.mustering, sources.settings)
            if sources.updating
            else None
        )
        self.freshening, self.evenings = self._handing_over(sources, now)
        self.convening = (
            Convening(
                sources.board, self.commands, self.starting, self.state, now, self._board_changed
            )
            if sources.board
            else None
        )
        self.day_ending = (
            DayEnding(
                sources.day_ends,
                sources.board,
                sources.daybook,
                self.starting,
                self.mustering,
                self.evenings,
                self.dispatching,
                self.state,
                self.speech.say,
            )
            if sources.day_ends and self.evenings
            else None
        )
        self.attaching = (
            Attaching(sources.attachments, self._offices_changed, self.evenings.closed)
            if sources.attachments and self.evenings
            else None
        )

    @property
    def numbering(self) -> Numbering | None:
        return Numbering(self.boards, lambda: self._teams.value) if self.boards else None

    @property
    def weighing(self) -> Weighing | None:
        return Weighing(self.boards, lambda: self._offices.value) if self.boards else None

    @cached_property
    def deciding(self) -> Deciding | None:
        if self.boards is None:
            return None
        return Deciding(self.boards, self.commands, lambda: self._people.value)

    @cached_property
    def commissioning(self) -> Commissioning | None:
        if self.boards is None:
            return None
        return Commissioning(self.boards, self.commands, lambda: self._people.value)

    @property
    def _feeds(self) -> tuple[_Feed[Any], ...]:
        return (
            self._offices,
            self._people,
            self._usage,
            self._teams,
            self._tallies,
            self._spending,
            self._limits,
            self._alerts,
            self._checkouts,
            self._safety,
            self._fit,
            self._helpers,
        )

    async def _patrol(self, patrolling: Patrolling) -> None:
        """Erst, wenn das Limit einmal gefragt ist: Ist es erreicht, weckt das Büro niemanden."""
        await self._limits.answered.wait()
        await self._distribute(patrolling.tend, self._needed_for_patrol)

    @property
    def _needed_for_patrol(self) -> tuple[_Feed[Any], ...]:
        """Auch die Helfer: Wer auf einen wartet, tut etwas."""
        return (self._offices, self._people, self._tallies, self._alerts, self._helpers)

    def _patrolled(self) -> Patrol | None:
        """`None`, solange die Wachrunde nicht sieht, was los ist. Dann stupst sie auch niemanden
        an, und der Nutzer soll jede Warnung selbst lesen."""
        if not self.patrolling or not all(feed.current for feed in self._needed_for_patrol):
            return None
        return self.patrolling.shown()

    @property
    def _needed_for_closing(self) -> tuple[_Feed[Any], ...]:
        return (self._offices, self._people, self._usage, self._teams, self._checkouts)

    def _mute(self) -> frozenset[str]:
        people = masked(self._people.value, self._fit.value)
        return frozenset(person.id for person in people if person.mute)

    def _diagnosing(self, sources: Sources, now: Callable[[], datetime]) -> Diagnosing | None:
        if not sources.diagnostics:
            return None
        return Diagnosing(
            sources.diagnostics,
            version=sources.version,
            offices=lambda: self._offices.value,
            fit=lambda: self._fit.value,
            pulses=self.pulses,
            in_background=sources.terminals.in_background if sources.terminals else None,
            now=now,
        )

    def _handing_over(
        self, sources: Sources, now: Callable[[], datetime]
    ) -> tuple[Freshening | None, Evenings | None]:
        """Was jemandem hilft, ein Gespräch gut zu Ende zu bringen."""
        attachments = sources.attachments
        if not attachments:
            return None, None
        evenings = Evenings(
            attachments,
            self.commands,
            self.state,
            now,
            self.speech.say,
            changed=self.dispatch_changed,
            dispatching=self.dispatching,
            starting=self.starting,
            board=sources.board,
            plays=timedelta(seconds=self._pace.meeting),
        )
        if not (sources.fresh_notes and self.dispatching):
            return None, evenings
        freshening = Freshening(
            sources.fresh_notes,
            attachments,
            self.commands,
            self.dispatching,
            lambda: assemble(now(), self._readings(), ()),
            now,
            changed=self._offices.wanted.set,
            before=self._before,
        )
        return freshening, evenings

    def _handing_out(
        self, sources: Sources, now: Callable[[], datetime]
    ) -> tuple[Dispatching | None, Enlisting | None]:
        """Karten gehen an eine Person, die schon da ist, oder an eine, die dafür kommt."""
        dispatching = (
            Dispatching(
                sources.delivering,
                self.commands,
                sources.attachments,
                self._readings,
                now,
                self._before,
                self.starting.is_waiting,
            )
            if sources.delivering and sources.attachments
            else None
        )
        enlisting = (
            Enlisting(
                self.starting,
                sources.delivering,
                sources.grounds,
                self._readings,
                self._board_changed,
            )
            if sources.delivering and sources.grounds
            else None
        )
        return dispatching, enlisting

    def _looking_after(
        self, sources: Sources, now: Callable[[], datetime]
    ) -> tuple[Rehoming | None, Patrolling | None, Mending | None]:
        """Damit nichts still liegen bleibt."""
        board = sources.board
        rehoming = Rehoming(board, self.commands, self._readings) if board else None
        patrolling = (
            Patrolling(sources.patrol, board, self.commands, self._readings, now)
            if sources.patrol and board
            else None
        )
        mending = (
            Mending(board, rehoming, self.commands, patrolling, self._readings, now)
            if board and rehoming and patrolling
            else None
        )
        return rehoming, patrolling, mending

    def _before(self, person: str, number: int) -> Sentence | None:
        return self.trailing.before(person, number) if self.trailing else None

    def _foresee(self, office: Office, folder: str, person: str) -> None:
        if self.trailing:
            self.trailing.foresee(office, folder, person)

    def _preferences(self, sources: Sources) -> Preferences | None:
        if not (sources.settings and sources.attachments and self.securing):
            return None
        return Preferences(
            sources.settings,
            sources.attachments,
            self.securing,
            self.speech,
            autostart=sources.autostart,
            dispatch=self.dispatching.change if self.dispatching else None,
            merging=self.queueing.change if self.queueing else None,
            entrusting=self.entrusting,
            version=sources.version,
            offices=lambda: self._offices.value,
            changed=self._offices_changed,
            shown=self._show_again,
        )

    @contextlib.asynccontextmanager
    async def open(self) -> AsyncGenerator[None]:
        tasks = [asyncio.create_task(self._follow_source(feed)) for feed in self._feeds]
        first = [feed.answered for feed in self._feeds]
        if self.judging:
            looked = asyncio.Event()
            first.append(looked)
            tasks.append(asyncio.create_task(self._watch_media(self.judging, looked)))
        tasks += [asyncio.create_task(duty) for duty in self._duties()]
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(self._pace.first_reading):
                for answered in first:
                    await answered.wait()
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self.joining:
                await asyncio.to_thread(self.joining.close)
            if self.first_steps:
                await asyncio.to_thread(self.first_steps.close)
            if self._witness:
                await self._recorded(asyncio.to_thread(self._witness.close))

    def _duties(self) -> Iterator[Coroutine[Any, Any, None]]:
        """Was nebenher läuft, solange das Büro offen ist."""
        yield self._publish()
        if self.freshening:
            yield self._freshen(self.freshening)
        if self.evenings:
            yield self._go_home(self.evenings)
        if self.judging:
            yield self._follow_verdicts(self.judging)
        yield self._muster()
        if self.dispatching:
            yield self._dispatch(self.dispatching)
        yield from (
            self._distribute(it.tend)
            for it in (
                self.distributing,
                self.replying,
                self.regating,
                self.ruling,
                self.guiding,
                self.entrusting,
                self.convening,
                self.scheduling,
            )
            if it
        )
        yield from (self._patrol(it) for it in (self.patrolling,) if it)
        if self.arriving:
            yield self._distribute(self.arriving.look)
        yield from self._duties_after_git()
        if self.joining:
            yield self._resume(self.joining)
        if self.queueing:
            yield self._queue(self.queueing)
        if self._witness:
            yield self._keep_record(self._witness)

    def _duties_after_git(self) -> Iterator[Coroutine[Any, Any, None]]:
        if self.trailing:
            what = "Hauptbranch einholen"  # kein Text: Steht nur im Protokoll.
            yield self._keep_up(partial(self._follow_main, self.trailing), what)
        if self.surveying:
            what = "Wer welche Dateien ändert"  # kein Text: Steht nur im Protokoll.
            yield self._keep_up(self.surveying.look, what)

    def state(self) -> State:
        sources = {feed: feed.status(self._pace.stalled) for feed in self._feeds}
        record = (self._record,) if self._record else ()
        state = assemble(self._now(), self._readings(), (*sources.values(), *record))
        if all(sources[feed].ok for feed in self._needed_for_closing):
            return state
        return replace(state, closing=in_doubt(state.closing))

    def _readings(self) -> Readings:
        return Readings(
            offices=self._offices.value,
            people=self._people.value,
            usage=self._usage.value,
            teams=self._teams.value,
            boards=self._tallies.value if self._tallies.ever_read else None,
            spending=self._spending.value,
            limits=self._limits.value,
            alerts=self._alerts.value,
            checkouts=self._checkouts.value,
            places=self._floor.places() if self._floor else {},
            rendered=self._floor.rendered() if self._floor else (),
            held=self._roles.last_held() if self._roles else {},
            safety=self._safety.value,
            fit=self._fit.value,
            helpers=self._helpers.value,
            musters=self.mustering.shown(),
            leavings=self.evenings.leavings() if self.evenings else {},
            media=self.judging.news() if self.judging else {},
            passed=self.dispatching.passed if self.dispatching else {},
            queues=self.queueing.shown() if self.queueing else {},
            contacts=self._contacts(),
            catching_up=self.catching_up.shown() if self.catching_up else {},
            day_ends=self.day_ending.latest() if self.day_ending else {},
            coming=self._coming(),
            patrol=self._patrolled(),
        )

    def _coming(self) -> Mapping[str, Collection[str]]:
        """Gefragt wird nur, wo eine Karte bei jemandem hängt, der nicht zu sehen ist."""
        here = present(self._people.value)
        gone = {
            office: {each.by.role for each in orphaned(board.held, here) if each.by.role}
            for office, board in self._tallies.value.items()
        }
        return {office: self.starting.coming(office, roles) for office, roles in gone.items()}

    def pulses(self) -> tuple[Pulse, ...]:
        """Alle Quellen, wie sie im Stand stehen."""
        record = (Pulse(self._record, self._recorded_at),) if self._record else ()
        return (*(feed.pulse(self._pace.stalled) for feed in self._feeds), *record)

    def load_hour(self) -> tuple[SharedMoment, ...]:
        """Die Last der letzten Stunde, das Älteste zuerst."""
        return shared(self._load_hour.until(self._now()), self._offices.value, self._people.value)

    def text(self, person: str, text: str) -> str | None:
        """Siehe `whole_text`. Dafür wird nichts gelesen, auch kein Protokoll."""
        return whole_text(self.state(), person, text)

    def helper(self, identifier: str) -> Helper | None:
        """Alles über einen Helfer, solange die Quelle ihn kennt."""
        found = (each for each in self._helpers.value.helpers if each.id == identifier)
        return next(found, None)

    def talk(self, person: str, before: str | None, after: str | None) -> TalkPage:
        """Eine Seite des Gesprächs, ohne Stelle die neueste. Liest dafür im Protokoll: nur aus
        einem eigenen Thread. Wirft `UnknownPersonError` und `OSError`."""
        found = next((each for each in self._people.value if each.id == person), None)
        if self._talks is None or found is None:
            raise UnknownPersonError
        if before is not None:
            return self._talks.before(found, before)
        return self._talks.after(found, after) if after else self._talks.latest(found)

    def give_role(self, person: str, role: str | None) -> None:
        """Siehe `Roles`. Im Stand steht es nach der nächsten Lesung der Personen."""
        if self._roles is None:
            raise UnknownPersonError
        self._roles.give_role(person, role)

    def withdraw(self, person: str, letter: str) -> None:
        """Siehe `Controls`. War es die Bitte um eine Übergabe, ist auch die zurückgenommen, und
        standen Urteile darin, sind sie wieder offen."""
        mailbox = self.commands.withdraw(person, letter)
        if self.judging:
            self.judging.withdrawn(mailbox, letter)
        for writer in (
            self.relieving,
            self.evenings,
            self.dispatching,
            self.distributing,
            self.ruling,
            self.guiding,
            self.replying,
            self.heralding,
            self.catching_up,
            self.patrolling,
        ):
            if writer:
                writer.withdrawn(person, letter)

    async def acknowledge(self, alert: str) -> None:
        """Siehe `Acknowledgements`. Im Stand fehlt die Warnung nach der nächsten Lesung. Bei einer
        Antwort, die sich nicht zustellen lässt, merkt es sich das Board, und dass jemand nicht nach
        Hause geht, der Feierabend. Was die Wachrunde fand, merkt sie sich selbst."""
        if self.replying and await asyncio.to_thread(self.replying.let_go, alert):
            self._tallies.wanted.set()
            return
        if self.evenings and await asyncio.to_thread(self.evenings.let_go, alert):
            return
        if self.patrolling and await asyncio.to_thread(self.patrolling.let_go, alert):
            return
        if self._acknowledgements is None:
            raise UnknownAlertError
        await asyncio.to_thread(self._acknowledgements.acknowledge, alert)
        self._alerts.wanted.set()

    async def follow(self) -> AsyncGenerator[State | Event]:
        """Erst der Stand, dann alles Neue. Endet, wenn der Empfänger zu weit zurückliegt."""
        news: asyncio.Queue[State | Event | None] = asyncio.Queue(BACKLOG)
        self._listeners.add(news)
        try:
            yield self.state()
            while (item := await news.get()) is not None:
                yield item
        finally:
            self._listeners.discard(news)

    @property
    def watched(self) -> bool:
        """Ob irgendwo eine Seite offen ist."""
        return bool(self._listeners)

    def dismiss(self) -> None:
        """Beendet alle Ströme. Von selbst enden sie nie, der Server würde beim Beenden warten."""
        for news in tuple(self._listeners):
            self._end(news)

    async def _follow_source(self, feed: _Feed[Any]) -> None:
        while True:
            events = await feed.read(self._now)
            # Erst nach dem Warten zugreifen: `_send_news` tauscht die Liste inzwischen aus.
            self._events.extend(events)
            if self._witness:
                self._unrecorded.extend(events)
            if feed is self._teams and self._took_over():
                self._offices.wanted.set()
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(feed.interval):
                    await feed.wanted.wait()
            feed.wanted.clear()

    def _took_over(self) -> bool:
        """Ob die Rollen eines Büros eben in die Datenbank kamen und seine Einstellungen hier noch
        von vorher sind. Sonst zählte die Tabelle in `ABLAUF.md` noch ein paar Sekunden."""
        teams = self._teams.value
        return any(
            not office.roles.adopted and (team := teams.get(office.id)) and team.table
            for office in self._offices.value
        )

    def _offices_changed(self) -> None:
        """Wer jetzt wo hingehört, wissen diese Quellen erst, wenn sie noch einmal nachsehen."""
        for feed in (
            self._offices,
            self._people,
            self._teams,
            self._tallies,
            self._spending,
            self._checkouts,
            self._helpers,
        ):
            feed.wanted.set()

    def _board_changed(self) -> None:
        """Ein alter Stand hängt wieder am Board, oder seine Kopie liegt jetzt anderswo."""
        for feed in (self._offices, self._tallies, self._safety):
            feed.wanted.set()

    def dispatch_changed(self) -> None:
        """Der Nutzer hat es anders eingestellt, oder eine Karte ging hinaus."""
        self._offices.wanted.set()
        self._tallies.wanted.set()

    def _merge_changed(self) -> None:
        """Ein Commit kam in den Hauptbranch, und an der Karte steht es."""
        for feed in (self._tallies, self._checkouts):
            feed.wanted.set()

    def _source_changed(self) -> None:
        """Ein Büro hat seine Dateien aufs Board geholt."""
        for feed in (self._tallies, self._teams, self._safety):
            feed.wanted.set()

    def _language_changed(self) -> None:
        if self.preferences:
            self.preferences.spoken()
        self._show_again()

    def _show_again(self) -> None:
        """Der Stand sagt dasselbe, aber in anderen Worten: Er geht mit dem nächsten Takt hinaus."""
        self._shown = None

    async def _freshen(self, freshening: Freshening) -> None:
        await self._regularly(
            "Weitermachen nach der Karte",  # kein Text: Steht nur im Protokoll.
            freshening.tend,
            lambda: any(each.freshness.mode is Mode.ALONE for each in self._offices.value),
        )

    async def _go_home(self, evenings: Evenings) -> None:
        await self._regularly(
            "Feierabend",  # kein Text: Steht nur im Protokoll.
            lambda: self._end_the_day(evenings),
            lambda: bool(evenings.leavings()) or any(each.evening for each in self._offices.value),
        )

    def _end_the_day(self, evenings: Evenings) -> None:
        evenings.tend()
        if self.day_ending:
            self.day_ending.tend()

    async def _regularly(
        self, name: str, tend: Callable[[], None], wanted: Callable[[], bool]
    ) -> None:
        failure: str | None = None
        while True:
            await asyncio.sleep(self._pace.freshen)
            if not wanted():
                continue
            try:
                await asyncio.to_thread(tend)
            except Exception as error:  # sonst geschähe nie wieder etwas von selbst
                if failure != type(error).__name__:
                    logger.exception(name)
                failure = type(error).__name__
            else:
                failure = None

    async def _watch_media(self, judging: Judging, looked: asyncio.Event) -> None:
        """`looked`: Es hat einmal nachgesehen. Vorher fehlte die Zeile im ersten Stand."""
        failure: str | None = None
        await self._offices.answered.wait()
        while True:
            what = "Neues in der Mediathek"  # kein Text: Steht nur im Protokoll.
            failure = await self._tried(judging.refresh, what, failure)
            looked.set()
            await asyncio.sleep(self._pace.media)

    async def _follow_verdicts(self, judging: Judging) -> None:
        failure: str | None = None
        await self._offices.answered.wait()
        while True:
            what = "Urteile unterwegs"  # kein Text: Steht nur im Protokoll.
            failure = await self._tried(judging.follow, what, failure)
            await asyncio.sleep(self._pace.letters)

    async def _tried(self, work: Callable[[], None], name: str, before: str | None) -> str | None:
        """Was schiefging, damit derselbe Fehler nur einmal im Protokoll steht. Ohne das endete die
        Schleife, und niemand sähe je wieder nach."""
        try:
            await asyncio.to_thread(work)
        except Exception as error:
            if before != type(error).__name__:
                logger.exception(name)
            return type(error).__name__
        return None

    async def _keep_record(self, witness: Witness) -> None:
        while True:
            await asyncio.sleep(witness.interval)
            await self._recorded(self._show(witness))

    async def _show(self, witness: Witness) -> None:
        events, self._unrecorded = self._unrecorded, []
        await asyncio.to_thread(witness.see, self.state(), events, self.speech.say)

    async def _recorded(self, writing: Awaitable[None]) -> None:
        try:
            await writing
        except Exception as error:
            known = isinstance(error, SourceError)
            hint = error.hint if known else _unexpected(error)
            if not known and (self._record is None or self._record.hint != hint):
                logger.exception("Verlauf", extra={"said": sentence("trouble.history")})
            self._record = SourceStatus(_HISTORY, hint, self._recorded_at)
        else:
            self._record, self._recorded_at = SourceStatus(_HISTORY), self._now()

    async def _resume(self, joining: Joining) -> None:
        """Einmal, sobald das Büro weiß, welche Projekte es gibt."""
        await self._offices.answered.wait()
        for office in self._offices.value:
            if not office.found:
                continue
            try:
                await asyncio.to_thread(joining.resume, office)
            except BoardError as error:
                logger.warning("Zusammenführen nach dem Neustart: %s", error)
            except Exception:  # sonst begänne die Merge-Schlange nie, auch in anderen Büros nicht
                logger.exception("Zusammenführen nach dem Neustart")
        self._resumed.set()

    async def _queue(self, queueing: Queueing) -> None:
        """Wie `_dispatch`, und erst, wenn aufgeräumt ist."""
        failure: str | None = None
        await self._resumed.wait()
        while True:
            await asyncio.sleep(self._pace.dispatch)
            needed = (self._offices, self._people, self._tallies, self._checkouts)
            if not all(feed.current for feed in needed):
                continue
            try:
                await queueing.tend()
            except Exception as error:  # sonst führt es still nichts mehr zusammen
                if failure != type(error).__name__:
                    logger.exception("Die Merge-Schlange setzt aus")
                failure = type(error).__name__
            else:
                failure = None

    async def _muster(self) -> None:
        """Startet nur, wen der Nutzer mit „Team starten“ gerufen hat."""
        while True:
            await asyncio.sleep(self._pace.muster)
            if self.mustering.shown():
                await asyncio.to_thread(self.mustering.step)

    async def _dispatch(self, dispatching: Dispatching) -> None:
        """Nur mit frischen Angaben: Wer nach alten frei ist, arbeitet vielleicht längst."""
        failure: str | None = None
        while True:
            await asyncio.sleep(self._pace.dispatch)
            needed = (self._offices, self._people, self._tallies)
            # Ohne das Git von jetzt ginge gleich nach dem Start hinaus, was noch warten soll.
            once = (self._limits, self._checkouts)
            if not all(feed.current for feed in needed) or not all(
                feed.answered.is_set() for feed in once
            ):
                continue
            try:
                if await asyncio.to_thread(dispatching.tend):
                    self.dispatch_changed()
            except Exception as error:  # sonst stellt es still nichts mehr zu
                if failure != type(error).__name__:
                    logger.exception("Das Zustellen setzt aus")
                failure = type(error).__name__
            else:
                failure = None

    async def _distribute(
        self, tend: Callable[[], bool], needed: Sequence[_Feed[Any]] = ()
    ) -> None:
        """Wie `_dispatch`: Wer nach alten Angaben da ist, ist vielleicht längst gegangen."""
        failure: str | None = None
        needed = needed or (self._offices, self._people, self._tallies)
        while True:
            await asyncio.sleep(self._pace.dispatch)
            if not all(feed.current for feed in needed):
                continue
            try:
                if await asyncio.to_thread(tend):
                    self._tallies.wanted.set()
            except Exception as error:  # sonst verteilt es still nichts mehr
                if failure != type(error).__name__:
                    logger.exception("Das Verteilen setzt aus")
                failure = type(error).__name__
            else:
                failure = None

    @staticmethod
    def _answered(replying: Replying, regating: Regating) -> Callable[[str, int], None]:
        """Was gleich nach der Antwort des Nutzers hinausgeht."""

        def deliver(office: str, number: int) -> None:
            replying.deliver(office, number)
            regating.deliver(office)

        return deliver

    def _follow_main(self, trailing: Trailing) -> None:
        """Eine Runde: Wie weit ist der Hauptbranch, wen geht das an, und wer holt gerade auf?"""
        trailing.look()
        for each in (self.heralding, self.catching_up):
            if each:
                each.tend()

    async def _keep_up(self, work: Callable[[], None], what: str) -> None:
        """Wie `_dispatch`, nur mit frischen Angaben."""
        failure: str | None = None
        while True:
            await asyncio.sleep(self._pace.dispatch)
            if all(feed.current for feed in (self._offices, self._people, self._checkouts)):
                failure = await self._tried(work, what, failure)

    async def _publish(self) -> None:
        failure: str | None = None
        while True:
            await asyncio.sleep(self._pace.publish)
            try:
                self._send_news()
            except Exception as error:  # sonst verstummt der Strom, und niemand erfährt es
                if failure != type(error).__name__:
                    logger.exception(
                        "Der Strom setzt aus", extra={"said": sentence("trouble.stream")}
                    )
                failure = type(error).__name__
            else:
                failure = None

    def _send_news(self) -> None:
        # Erst leeren: Ein Ereignis, das sich nicht einordnen lässt, stört nur eine Runde.
        events, self._events = self._events, []
        if self.preferences and self.preferences.catch_up():
            self._show_again()
        if not self._listeners:
            return
        events.sort(key=lambda event: event.at)
        state = self.state()
        now = asyncio.get_running_loop().time()
        due = now - self._shown_at >= self._pace.heartbeat
        if self._shown is None or events or due or not same_news(state, self._shown):
            # Der Stand zuerst: Wer in einem Ereignis vorkommt, ist der Seite dann bekannt.
            self._send(state)
            self._shown, self._shown_at = state, now
        for event in events:
            self._send(event)

    def _send(self, item: State | Event) -> None:
        for news in tuple(self._listeners):
            try:
                news.put_nowait(item)
            except asyncio.QueueFull:
                self._end(news)

    def _end(self, news: asyncio.Queue[State | Event | None]) -> None:
        self._listeners.discard(news)
        while not news.empty():
            news.get_nowait()
        news.put_nowait(None)
