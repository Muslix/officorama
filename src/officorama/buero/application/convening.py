"""„Meeting einberufen“, auch ohne Feierabend: Der Prüfer wertet aus, was am Board steht
(docs/adr/0077-meeting-mit-moderator.md)."""

from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.domain.meetings import running
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.buero.application.commands import Commands
from officorama.buero.application.evening import NotNowError
from officorama.buero.application.evening_meeting import (
    COMES,
    LIMIT,
    abandon,
    assignment,
    examiner_role,
    no_board,
    not_come,
    open_meeting,
)
from officorama.buero.application.mustering import reason_of
from officorama.buero.application.starting import Starting
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Condition, Person
from officorama.buero.domain.starting import NoStartsError
from officorama.buero.domain.state import OfficeState, State
from officorama.shared.language import sentence
from officorama.shared.roles import is_examiner, is_lead


@dataclass(frozen=True, slots=True)
class _Called:
    meeting: int
    leads: Callable[[str | None], bool]
    """Ob jemand mit dieser Rolle es leitet."""
    here: bool
    """Ob er schon da war. Einer, der erst startet, darf noch fehlen."""


class Convening:
    """Aus jedem Thread. Der Feierabend hält sein Meeting selbst, höchstens eines läuft."""

    def __init__(
        self,
        board: Board,
        commands: Commands,
        starting: Starting | None,
        state: Callable[[], State],
        now: Callable[[], datetime],
        changed: Callable[[], None],
    ) -> None:
        self._board = board
        self._commands = commands
        self._starting = starting
        self._state = state
        self._now = now
        self._changed = changed
        self._lock = Lock()
        self._called: dict[str, _Called] = {}
        """Je Büro das zuletzt einberufene. Nach einem Neustart gilt nur noch die Zeit."""

    def convene(self, office: str) -> None:
        """Wirft `NotNowError`. Dann läuft auch keines."""
        with self._lock:
            place = self._office(office)
            if not place.founded:
                raise NotNowError(sentence("meeting.no_team"))
            role = examiner_role(place)
            leads = is_lead if role is None else is_examiner
            chair = next(
                (
                    each.person
                    for each in place.members
                    if leads(each.person.role) and _is_reachable(each.person)
                ),
                None,
            )
            if role is None and chair is None:
                raise NotNowError(sentence("meeting.no_lead"))
            try:
                number = open_meeting(self._board, place, self._now())
            except RefusedError as error:
                raise NotNowError(error.sentence) from None
            except BoardError as error:
                raise NotNowError(no_board(error)) from None
            self._called[office] = _Called(number, leads, here=chair is not None)
            try:
                self._call(place, chair, role or "")
            except Exception as error:
                abandon(self._board, office, number)
                why = (
                    sentence("meeting.not_reached", name=chair.name)
                    if chair
                    else not_come(reason_of(error))
                )
                raise NotNowError(why) from error
            finally:
                self._changed()

    def call_off(self, office: str) -> None:
        """Der Nutzer bricht es ab. War es schon vorbei, ändert sich nichts."""
        with self._lock:
            self._office(office)
            if left := running(self._board.meetings.every(office)):
                abandon(self._board, office, left.number)
                self._changed()

    def tend(self) -> bool:
        """Räumt weg, was niemand mehr zu Ende bringt. `True`, wenn sich am Board etwas tat."""
        found, now = False, self._now()
        for place in self._state().offices:
            left = place.board.running_meeting if place.board else None
            if left and now - left.begun > self._patience(place, left.number):
                with suppress(BoardError):
                    self._board.meetings.abandon(place.office.id, left.number)
                    found = True
        return found

    def _patience(self, place: OfficeState, number: int) -> timedelta:
        """So lange darf es seit dem Beginn dauern. Wer es leitet und wieder geht, kommt nicht
        zurück."""
        called = self._called.get(place.office.id)
        if called is None or called.meeting != number:
            return COMES + LIMIT
        if any(
            called.leads(each.person.role) and each.person.condition is not Condition.AWAY
            for each in place.members
        ):
            self._called[place.office.id] = replace(called, here=True)
            return COMES + LIMIT
        return timedelta() if called.here else COMES

    def _call(self, place: OfficeState, chair: Person | None, role: str) -> None:
        if chair:
            self._commands.write(chair.id, assignment(place))
            return
        if self._starting is None:
            raise NoStartsError
        self._starting.start(place.office.id, role, assignment=assignment(place))

    def _office(self, office: str) -> OfficeState:
        for place in self._state().offices:
            if place.office.id == office:
                return place
        raise UnknownOfficeError


def _is_reachable(person: Person) -> bool:
    return person.condition is not Condition.AWAY and person.mailbox is not None and not person.mute
