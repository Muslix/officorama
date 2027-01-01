"""Das Meeting am Schluss: Der Prüfer leitet es allein und wertet aus, was am Board steht (Spec 8,
docs/adr/0077-meeting-mit-moderator.md). Fehlt seine Rolle im Büro, leitet es die Leitung.

Hier geht es nur weiter, wenn der Nutzer „Feierabend“ mit Meeting gedrückt hat. Was schiefgeht,
beendet das Meeting und nie den Feierabend.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import replace
from datetime import datetime, timedelta

from officorama.board.application.board import Board
from officorama.board.domain.meetings import Stage as Held
from officorama.board.domain.meetings import last_held, running
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.buero.application.commands import Commands
from officorama.buero.application.evening_post import recall
from officorama.buero.application.mustering import AFTERWARDS, reason_of
from officorama.buero.application.starting import Starting
from officorama.buero.domain.evening import Evening, Meeting, MeetingStage, Told
from officorama.buero.domain.homeward import Stage, everyone_ready, has_answered
from officorama.buero.domain.readings import Condition, Person
from officorama.buero.domain.starting import NoStartsError
from officorama.buero.domain.state import Member, OfficeState
from officorama.shared.language import Say, Sentence, sentence, speaking
from officorama.shared.roles import is_examiner, is_lead
from officorama.team.domain.team import Review

logger = logging.getLogger(__name__)

COMES = timedelta(minutes=3)
"""So lange darf der Prüfer brauchen, bis er da ist."""
LIMIT = timedelta(minutes=30)
"""So lange dauert es höchstens."""


def plays_for(review: Review) -> timedelta:
    """So lange spielt die Seite es vor, wie in `static/room/meeting.mjs`."""
    seconds = 7 + sum(2 + len(each.text or "") / 17 for each in review.speeches)
    return timedelta(seconds=seconds)


class EveningMeeting:
    """Unter der Sperre des Feierabends (`Evenings`)."""

    def __init__(
        self,
        board: Board,
        starting: Starting | None,
        commands: Commands,
        now: Callable[[], datetime],
        say: Say,
        keep: Callable[[str, Evening], None],
    ) -> None:
        """`say` ist für den Nutzer. Den Sitzungen schreibt es in der Sprache ihres Büros."""
        self._board = board
        self._starting = starting
        self._commands = commands
        self._now = now
        self._say = say
        self._keep = keep

    def step(self, place: OfficeState, evening: Evening) -> Evening:
        """Einen Schritt weiter, wenn es so weit ist. Was sich ändert, ist danach gespeichert."""
        meeting = evening.meeting
        if meeting is None or not meeting.is_open:
            return evening
        if meeting.stage is MeetingStage.CHECKING:
            return self._check(place, evening, meeting)
        ways = {each.person.id: each.homeward for each in place.members}
        return self._begin(place, evening, meeting) if everyone_ready(evening, ways) else evening

    def skip(self, place: OfficeState, evening: Evening) -> Evening:
        """Der Nutzer lässt es ausfallen. War es schon vorbei, ändert sich nichts."""
        meeting = evening.meeting
        if meeting is None or not meeting.is_open:
            return evening
        return self._over(place, evening, meeting, MeetingStage.SKIPPED)

    def welcome(self, place: OfficeState, evening: Evening) -> Evening:
        """Kommt der bestellte Prüfer erst, wenn das Meeting schon ausgefallen oder gescheitert ist,
        geht er wieder nach Hause. Las er seinen Auftrag schon, macht er ihn vorher fertig.

        Das gilt auch, wenn alle anderen schon weg sind: Sonst liefe er allein weiter."""
        meeting = evening.meeting
        if meeting is None or meeting.is_open or not meeting.hired or meeting.examiner:
            return evening
        now, words = self._now(), assignment(place)
        for person in _examiners_here(place):
            # Wen der Nutzer selbst startet, der hat diesen Auftrag nicht und bleibt.
            if any(each.text == words for each in person.letters):
                recall(self._commands, person, Told(evening.begun, now, words))
                evening = evening.telling(person.id, Told(now, now + LIMIT))
                come = replace(meeting, examiner=person.id)
                again = replace(evening, meeting=come, over=None, stays=())
                return self._kept(place.office.id, again)
        return evening

    def forget(self, office: str, evening: Evening | None) -> None:
        """Den Feierabend gibt es nicht mehr. Dann läuft auch das Meeting nicht weiter."""
        if evening and evening.meeting and evening.meeting.stage is MeetingStage.CHECKING:
            abandon(self._board, office, evening.meeting.round)

    def _begin(self, place: OfficeState, evening: Evening, meeting: Meeting) -> Evening:
        now, office = self._now(), place.office.id
        try:
            held = last_held(self._board.meetings.every(office))
        except BoardError as error:
            return self._failed(place, evening, meeting, no_board(error))
        if held and held.ended and held.ended >= evening.begun:
            # Der Nutzer hat seit dem Klick selbst eines einberufen. Dann war das heute dieses.
            done = replace(meeting, since=held.ended, stage=MeetingStage.HELD, round=held.number)
            return self._kept(office, replace(evening, meeting=done))
        role = examiner_role(place)
        chair = _found(place, evening, is_lead if role is None else is_examiner)
        if role is None and chair is None:
            return self._failed(place, evening, meeting, sentence("meeting.no_lead"))
        try:
            number = open_meeting(self._board, place, now)
        except RefusedError:
            return self._join(place, evening, meeting, chair)
        except BoardError as error:
            return self._failed(place, evening, meeting, no_board(error))
        meeting = replace(meeting, since=now, stage=MeetingStage.CHECKING, round=number)
        if chair:
            meeting = replace(meeting, examiner=chair.person.id)
            asked = self._asked(place, evening, chair)
            return self._kept(office, replace(asked, meeting=meeting))
        # Erst merken: Bricht das Programm danach ab, startet niemand einen zweiten.
        hired = replace(meeting, hired=True)
        evening = self._kept(office, replace(evening, meeting=hired))
        try:
            if self._starting is None:
                raise NoStartsError
            self._starting.start(office, role or "", assignment=assignment(place))
        except Exception as error:  # Der Feierabend geht trotzdem weiter.
            why = reason_of(error)
            if why is None:
                logger.exception("Start zum Meeting")
            return self._failed(place, evening, hired, not_come(why))
        return evening

    def _join(
        self, place: OfficeState, evening: Evening, meeting: Meeting, chair: Member | None
    ) -> Evening:
        """Der Nutzer hat kurz davor selbst eines einberufen. Dann ist das heute dieses."""
        office = place.office.id
        left = running(self._board.meetings.every(office))
        if left is None:
            return evening  # Eben zu Ende. Die nächste Runde beginnt es neu.
        joined = replace(
            meeting,
            since=self._now(),
            stage=MeetingStage.CHECKING,
            round=left.number,
            examiner=chair.person.id if chair else None,
        )
        return self._kept(office, replace(evening, meeting=joined))

    def _check(self, place: OfficeState, evening: Evening, meeting: Meeting) -> Evening:
        now, held = self._now(), place.board.held_meeting if place.board else None
        # Oder gleich danach noch ein weiteres. Eines aus einer Sicherung begann davor, auch wenn es
        # eine höhere Nummer hat.
        if held and (held.number == meeting.round or held.begun > meeting.since):
            over = replace(meeting, stage=MeetingStage.HELD, since=now)
            return self._kept(place.office.id, replace(evening, meeting=over))
        if meeting.examiner is None:
            return self._await(place, evening, meeting)
        why = _trouble(place, evening, meeting, now)
        if why is None or self._is_recorded(place.office.id, meeting):
            return evening
        return self._failed(place, evening, meeting, why)

    def _is_recorded(self, office: str, meeting: Meeting) -> bool:
        """Der Stand hinkt nach: Vielleicht steht das Ergebnis schon am Board."""
        try:
            every = self._board.meetings.every(office)
        except BoardError:
            return False
        return any(each.number == meeting.round and each.stage is Held.HELD for each in every)

    def _await(self, place: OfficeState, evening: Evening, meeting: Meeting) -> Evening:
        """Bis der Prüfer da ist. Dann gilt der Feierabend auch für ihn, sonst bliebe er."""
        now, office = self._now(), place.office.id
        for person in _examiners_here(place):
            evening = evening.telling(person.id, Told(now, now + LIMIT))
            here = replace(meeting, since=now, examiner=person.id)
            return self._kept(office, replace(evening, meeting=here))
        failed = self._starting.failures(office).items() if self._starting else ()
        trouble = next((why for role, why in failed if is_examiner(role)), None)
        if trouble:
            return self._failed(place, evening, meeting, not_come(AFTERWARDS[trouble]))
        if now - meeting.since > COMES:
            return self._failed(place, evening, meeting, not_come(sentence("terminal.missing")))
        return evening

    def _asked(self, place: OfficeState, evening: Evening, member: Member) -> Evening:
        """Die Nachricht schreibt der Feierabend wie jede andere: genau einmal, und noch einmal,
        wenn es nicht gleich geht."""
        now, told = self._now(), evening.told[member.person.id]
        told = replace(
            told,
            heard=told.heard or told.letter is not None,
            until=max(told.until, now + LIMIT),
            text=assignment(place),
            said=now,
            letter=None,
            for_meeting=True,
        )
        return evening.telling(member.person.id, told)

    def _failed(
        self, place: OfficeState, evening: Evening, meeting: Meeting, why: Sentence
    ) -> Evening:
        said = replace(meeting, why=self._say(why))
        return self._over(place, evening, said, MeetingStage.FAILED)

    def _over(
        self, place: OfficeState, evening: Evening, meeting: Meeting, stage: MeetingStage
    ) -> Evening:
        """Was dafür noch niemand gelesen hat, kommt zurück. Nach einem gescheiterten Meeting wartet
        auch niemand mehr auf die, bei denen es hängen blieb: Sie bleiben."""
        for member in place.members:
            person = member.person
            told = evening.told.get(person.id)
            # Der Bescheid zum Feierabend gilt weiter.
            if told is None or not (told.for_meeting or person.id == meeting.examiner):
                continue
            if told.for_meeting and recall(self._commands, person, told):
                told = replace(told, text="", said=None, letter=None, for_meeting=False)
            elif stage is MeetingStage.FAILED and not _is_ready(member):
                told = replace(told, without=True)
            evening = evening.telling(person.id, told)
        if meeting.stage is MeetingStage.CHECKING:
            abandon(self._board, place.office.id, meeting.round)
        over = replace(meeting, stage=stage, since=self._now())
        return self._kept(place.office.id, replace(evening, meeting=over))

    def _kept(self, office: str, evening: Evening) -> Evening:
        self._keep(office, evening)
        return evening


def assignment(place: OfficeState) -> str:
    """Was der Moderator zu tun hat, in der Sprache des Büros."""
    return speaking(place.office.language)(sentence("evening.text_examiner"))


def open_meeting(board: Board, place: OfficeState, now: datetime) -> int:
    """Seine Nummer. Läuft am Board noch eines, das zu lange dauert, ist es abgerissen, etwa weil
    das Programm mittendrin zu war."""
    office, review = place.office.id, place.team.review if place.team else None
    left = running(board.meetings.every(office))
    if left and now - left.begun > LIMIT:
        board.meetings.abandon(office, left.number)
    rhythm = place.office.meetings.value
    return board.meetings.open(office, review.number if review else 0, rhythm).number


def abandon(board: Board, office: str, number: int) -> None:
    """Lässt es sich gerade nicht eintragen, räumt es das nächste Meeting weg."""
    with suppress(BoardError):
        board.meetings.abandon(office, number)


def no_board(error: BoardError) -> Sentence:
    return sentence("meeting.no_board", why=error.problem)


def not_come(why: Sentence | None) -> Sentence:
    """Ohne sein Urteil wäre die nächste Änderung nur geraten."""
    return sentence("meeting.no_examiner", why=why or sentence("muster.not_started"))


def _examiners_here(place: OfficeState) -> Iterator[Person]:
    """Ohne die, deren Terminal sich noch nicht gemeldet hat."""
    for person in (each.person for each in place.members):
        silent = person.terminal is not None and person.terminal.trouble is not None
        if is_examiner(person.role) and person.condition is not Condition.AWAY and not silent:
            yield person


def _member(place: OfficeState, evening: Evening, person: str) -> Member | None:
    """Nur, wer noch da ist und zum Feierabend gehört."""
    told = evening.told.get(person)
    if told is None or told.without:
        return None
    here = (each for each in place.members if each.person.id == person)
    return next((each for each in here if each.person.condition is not Condition.AWAY), None)


def examiner_role(place: OfficeState) -> str | None:
    return next((each.offer.role for each in place.roles if is_examiner(each.offer.role)), None)


def _found(
    place: OfficeState, evening: Evening, plays: Callable[[str | None], bool]
) -> Member | None:
    mine = (each.person.id for each in place.members if plays(each.person.role))
    return next((each for who in mine if (each := _member(place, evening, who))), None)


def _trouble(
    place: OfficeState, evening: Evening, meeting: Meeting, now: datetime
) -> Sentence | None:
    """Warum es nichts mehr wird."""
    chair = _member(place, evening, meeting.examiner or "")
    if chair is None:
        return sentence("meeting.chair_gone")
    if why := _torn(chair):
        return why
    if has_answered(chair.person, chair.homeward):
        return sentence("meeting.nothing_recorded")
    return sentence("meeting.too_long") if now - meeting.since > LIMIT else None


def _is_ready(member: Member) -> bool:
    return member.homeward is not None and member.homeward.stage is Stage.READY


def _torn(member: Member) -> Sentence | None:
    """Woran sie abgerissen ist, etwa am Limit."""
    if member.homeward is None or member.homeward.torn is None:
        return None
    return sentence("meeting.torn", name=member.person.name, why=member.homeward.torn)
