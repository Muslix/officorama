"""Den Tagesabschluss aufschreiben, nachlesen und am nächsten Tag dort weitermachen (Spec 8,
docs/adr/0069-meeting-und-tagesabschluss.md)."""

import logging
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import replace
from datetime import date, datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.domain.actors import Actor
from officorama.board.domain.history import Entry
from officorama.board.domain.refusals import BoardError
from officorama.buero.application.dispatching import Dispatching
from officorama.buero.application.evening import Evenings, NotNowError
from officorama.buero.application.mustering import Mustering, waited
from officorama.buero.application.starting import Starting
from officorama.buero.domain.day_end import (
    DayEnd,
    DayEnds,
    Finished,
    Step,
    day_begins,
    day_of,
    merged,
    to_resume,
)
from officorama.buero.domain.day_summary import ended
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Office
from officorama.buero.domain.resuming import evening_model
from officorama.buero.domain.squads import Squad, SquadMember
from officorama.buero.domain.state import OfficeState, State
from officorama.buero.ports.day_ends import DayEndMemory
from officorama.buero.ports.daybook import Daybook
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, sentence, speaking
from officorama.verlauf.domain.recording import MarkKind

logger = logging.getLogger(__name__)

AGAIN = timedelta(minutes=1)
"""So oft zählt es Fertiges und Verbrauch nach, auch wenn sich im Stand nichts tut."""


class DayEnding:
    """Aus jedem Thread."""

    def __init__(
        self,
        memory: DayEndMemory,
        board: Board | None,
        daybook: Daybook | None,
        starting: Starting,
        mustering: Mustering,
        evenings: Evenings,
        dispatching: Dispatching | None,
        state: Callable[[], State],
        say: Say,
        clock: Callable[[], datetime] = waited,
    ) -> None:
        self._memory = memory
        self._board = board
        self._daybook = daybook
        self._starting = starting
        self._mustering = mustering
        self._evenings = evenings
        self._dispatching = dispatching
        self._state = state
        self._say = say
        self._clock = clock
        self._lock = Lock()
        self._ends: DayEnds | None = None
        """Was in der Datei steht; `None`, solange niemand hineingesehen hat."""
        self._written: dict[str, tuple[object, datetime]] = {}
        """Je Büro, was der Stand beim letzten Schreiben sagte, und wann das war."""

    def latest(self) -> Mapping[str, DayEnd]:
        """Je Büro der neueste. Lässt sich die Datei gerade nicht lesen, keiner."""
        with self._lock, suppress(OSError):
            return {office: days[-1] for office, days in self._load().items() if days}
        return {}

    def of(self, office: str, day: date | None = None) -> tuple[DayEnd | None, tuple[date, ...]]:
        """Der von `day`, sonst der neueste, und alle Tage, von denen es einen gibt."""
        with self._lock:
            days = self._load().get(office, ())
        wanted = (each for each in reversed(days) if day in (None, each.day))
        return next(wanted, None), tuple(each.day for each in days)

    def tend(self) -> None:
        """Schreibt auf, was sich getan hat, solange Feierabend ist."""
        state = self._state()
        for place in state.offices:
            if evening := self._evenings.latest(place.office):
                try:
                    self._write_down(state, place, evening)
                except OSError:  # Die nächste Runde kommt gleich.
                    logger.warning("Der Tagesabschluss ließ sich nicht speichern")

    def carry_on(self, office: str) -> None:
        """„Weitermachen“: Das Team vom letzten Tag kommt mit frischen Sitzungen.

        Wirft `NotNowError`, `SquadComingError`, `UnknownOfficeError`, `NoFolderError` oder
        `NoStartsError`; dann startet niemand."""
        state = self._state()
        place = next((each for each in state.offices if each.office.id == office), None)
        if place is None:
            raise UnknownOfficeError
        if evening := self._evenings.latest(place.office):
            if evening.over is None:
                raise NotNowError(sentence("day.still_evening"))
            with suppress(OSError):  # Gleich ist er weg, und mit ihm, wie er ausging.
                self._write_down(state, place, evening)
        end, _ = self.of(office)
        if end is None:
            raise NotNowError(sentence("day.none"))
        steps = [
            each
            for each in to_resume(end, ())
            if each.role and not self._starting.is_busy(office, each.role)
        ]
        if not steps:
            raise NotNowError(sentence("day.everyone_here"))
        members = tuple(self._member(each, place) for each in steps)
        self._mustering.bring(office, Squad(self._say(sentence("day.squad")), members))
        # Erst jetzt: Startet niemand, bleibt alles, wie es war.
        self._evenings.call_off(office)
        if self._dispatching:
            self._dispatching.resume(office)

    def _member(self, step: Step, place: OfficeState) -> SquadMember:
        role = step.role or ""
        # Ohne die Änderung aus dem Meeting: Für wen sie heute noch gilt, sagt der Einstieg vom
        # Board, und nur dort wird sie als bekannt eingetragen.
        words = [
            sentence("day.assignment", role=role),
            *([sentence("day.assignment_task", task=step.task)] if step.task else []),
            *([sentence("day.assignment_step", step=step.text)] if step.text else []),
        ]
        task = "\n\n".join(map(speaking(place.office.language), words))
        model = evening_model(step, place)
        return SquadMember(role, model, task=task, relieves=Actor(step.person, step.name, role))

    def _write_down(self, state: State, place: OfficeState, evening: Evening) -> None:
        office = place.office
        if evening.over and day_of(state.at) != day_of(evening.begun):
            return  # Was heute geschieht, gehört nicht mehr dazu.
        now = self._clock()
        seen = (
            evening,
            tuple((each.person.id, each.homeward, each.handover) for each in place.members),
            place.team.review if place.team else None,
            state.closing,
            tuple(notice.id for notice in state.for_you),
        )
        before = self._written.get(office.id)
        if before and before[0] == seen and (evening.over or now - before[1] < AGAIN):
            return
        end = ended(state, place, evening, self._handovers(office.id), self._say)
        end = self._counted(office, end)
        with self._lock:
            ends = self._load()
            ends = {**ends, office.id: merged(ends.get(office.id, ()), end)}
            self._memory.save(ends)
            self._ends = ends
        self._written[office.id] = (seen, now)

    def _handovers(self, office: str) -> Sequence[Entry]:
        with suppress(BoardError, OSError):
            return self._board.handovers(office) if self._board else ()
        return ()

    def _counted(self, office: Office, end: DayEnd) -> DayEnd:
        since = day_begins(end.begun)
        with suppress(SourceError):
            if self._daybook:
                news = self._daybook.news((office,), since)
                marks = [
                    each
                    for each in news.marks
                    if each.kind is MarkKind.DONE and each.project == office.folder
                ]
                spent = self._daybook.spent((office,), since)
                return replace(
                    end,
                    done=tuple(
                        Finished(each.at, each.text, news.names.get(each.person or ""))
                        for each in sorted(marks, key=lambda each: each.at)
                    ),
                    spent=spent and spent.weighted,
                )
        return end

    def _load(self) -> DayEnds:
        if self._ends is None:
            self._ends = self._memory.load()
        return self._ends
