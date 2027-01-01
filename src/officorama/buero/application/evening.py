"""Feierabend: allen Bescheid geben, zusehen, wie sie fertig werden, und sie nach Hause schicken
(Spec 8, docs/adr/0049-feierabend.md)."""

from collections.abc import Callable, Collection, Mapping
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from threading import Lock

from officorama.board.application.board import Board
from officorama.buero.application.commands import Commands
from officorama.buero.application.dispatching import Dispatching
from officorama.buero.application.evening_meeting import EveningMeeting, plays_for
from officorama.buero.application.evening_post import already_there, recall
from officorama.buero.application.mustering import waited
from officorama.buero.application.starting import Starting
from officorama.buero.domain.evening import (
    EXPIRES,
    MORE,
    Evening,
    Meeting,
    MeetingStage,
    Told,
)
from officorama.buero.domain.homeward import (
    PATIENCE,
    TRIES,
    Leaving,
    everyone_gone,
    goes_home,
    is_known,
)
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Condition, Office, Person
from officorama.buero.domain.state import Member, OfficeState, State
from officorama.buero.domain.staying import staying
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, Say, Sentence, sentence, speaking
from officorama.shared.roles import is_lead
from officorama.steuerung.domain.post import NotSteerableError


class NotNowError(Exception):
    """So geht es nicht, und `why` sagt dem Nutzer, woran es liegt."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


class Choice(StrEnum):
    """Was der Nutzer mit jemandem macht, der den Abend aufhält."""

    MORE_TIME = "mehr_zeit"
    WRAP_UP = "schluss"
    """Zwischenstand sichern und Schluss."""
    WITHOUT = "ohne"


@dataclass(frozen=True, slots=True)
class Plan:
    """Was der Nutzer in der Übersicht eingestellt hat."""

    people: Collection[str]
    text: str
    lead_text: str
    minutes: int
    home: bool
    meeting: bool = False
    """Bevor jemand geht, wertet der Prüfer aus, was alle gemeldet haben."""


class Evenings:
    """Aus jedem Thread."""

    def __init__(
        self,
        attachments: Attachments,
        commands: Commands,
        state: Callable[[], State],
        now: Callable[[], datetime],
        say: Say,
        changed: Callable[[], None],
        dispatching: Dispatching | None = None,
        starting: Starting | None = None,
        board: Board | None = None,
        plays: timedelta = timedelta(seconds=90),
        clock: Callable[[], datetime] = waited,
    ) -> None:
        """`board`: Ohne gibt es keine Meetings. `plays`: So lange spielt die Seite eines höchstens
        vor, gemessen mit `clock`."""
        self._attachments = attachments
        self._commands = commands
        self._state = state
        self._now = now
        self._changed = changed
        self._dispatching = dispatching
        self._lock = Lock()
        """Zwei Klicks zugleich, oder ein Klick und `tend`: Der zweite soll sehen, was der erste
        tat."""
        self._latest: dict[str, Evening | None] = {}
        """Je Büro, was hier zuletzt gespeichert wurde: Der Stand hinkt nach."""
        self._leavings: dict[str, Leaving] = {}
        self._meetings = (
            EveningMeeting(board, starting, commands, now, say, self._keep) if board else None
        )
        self._plays = plays
        self._clock = clock
        self._played: dict[str, datetime] = {}
        """Je Büro, bis wann die Seite das Meeting vorspielt."""

    def leavings(self) -> Mapping[str, Leaving]:
        """Je Person, wen das Büro nach Hause schickt."""
        return dict(self._leavings)

    def latest(self, office: Office) -> Evening | None:
        """Ihr Feierabend. Der Stand hinkt nach."""
        return self._evening(office)

    def begin(self, office: str, plan: Plan) -> None:
        """Läuft er schon, geschieht nichts: Niemand hört es zweimal."""
        if self._begin(office, plan) and self._dispatching:
            # Ohne `_lock`, denn es zieht Nachrichten zurück und kommt so bei `withdrawn` an. Ging
            # eben noch eine Karte hinaus, ist auch sie wieder da.
            self._dispatching.rest(office)
            self._changed()

    def _begin(self, office: str, plan: Plan) -> bool:
        with self._lock:
            place = self._office(office)
            running = self._evening(place.office)
            if running and running.over is None:
                return False
            now = self._now()
            chosen = [
                member
                for member in place.members
                if member.person.id in plan.people and _is_reachable(member.person)
            ]
            if not chosen:
                raise NotNowError(sentence("evening.nobody"))
            busy = {member.person.id for member in chosen if not _is_done(member)}
            until = now + timedelta(minutes=plan.minutes)
            told: dict[str, Told] = {}
            for member in chosen:
                leads = is_lead(member.person.role)
                # Hat noch jemand zu tun, führt die Leitung es zusammen, auch wenn sie gerade
                # nichts mehr hat.
                hears = bool(busy) if leads else member.person.id in busy
                text = (plan.lead_text if leads else plan.text) if hears else ""
                told[member.person.id] = Told(now, until, text, now)
            # Erst merken: Bricht das Programm danach ab, holt `tend` nach, wer nichts hörte.
            held = plan.meeting and self._meetings and place.founded
            evening = Evening(now, plan.home, told, meeting=Meeting(now) if held else None)
            self._played.pop(office, None)
            self._keep(office, evening)
            self._deliver(self._office(office), evening)
            return True

    def call_off(self, office: str) -> None:
        """„Doch weitermachen“, dann gehen auch wieder Karten hinaus. Ist der Feierabend schon
        vorbei, endet nur seine Anzeige."""
        if self._call_off(office) and self._dispatching:
            self._dispatching.resume(office)
            self._changed()

    def _call_off(self, office: str) -> bool:
        with self._lock:
            place = self._office(office)
            evening = self._evening(place.office)
            if evening is None:
                return False
            if evening.over is None:
                heard = [
                    (member.person, told)
                    for member in place.members
                    if (told := evening.told.get(member.person.id))
                ]
                # Zuerst: Wer schon fertig war, bekommt keine Nachricht, die ihn aufhielte.
                for person, _ in heard:
                    with suppress(UnknownPersonError, NotSteerableError):
                        self._commands.stay(person.id)
                for person, told in heard:
                    self._tell_go_on(person, told, place.office.language)
            if self._meetings:
                self._meetings.forget(office, evening)
            # Erst danach: Bricht es vorher ab, bleibt der Knopf stehen.
            self._keep(office, None)
            for member in place.members:
                self._leavings.pop(member.person.id, None)
            return evening.over is None

    def skip_meeting(self, office: str) -> None:
        """Der Nutzer lässt es ausfallen, auch mittendrin. Der Feierabend geht weiter."""
        with self._lock:
            place = self._office(office)
            if (evening := self._evening(place.office)) and self._meetings:
                self._meetings.skip(place, evening)

    def choose(self, person: str, choice: Choice) -> None:
        with self._lock:
            place, member = self._find(person)
            evening = self._evening(place.office)
            told = evening.told.get(person) if evening and evening.over is None else None
            if evening is None or told is None:
                raise NotNowError(sentence("evening.not_running"))
            now = self._now()
            match choice:
                case Choice.WITHOUT:
                    told = replace(told, without=True)
                case Choice.MORE_TIME:
                    told = replace(told, until=max(now, told.until) + MORE, without=False)
                case _:  # Zwischenstand sichern und Schluss.
                    if told.hurried and now <= told.until:
                        return  # Das hat sie eben erst gehört.
                    told = replace(
                        told,
                        heard=self._take_back(member.person, told),
                        until=now + MORE,
                        text=speaking(place.office.language)(sentence("evening.wrap_up")),
                        said=now,
                        letter=None,
                        hurried=True,
                        without=False,
                        for_meeting=False,
                    )
            evening = evening.telling(person, told)
            self._keep(place.office.id, evening)
            self._deliver(place, evening)

    def leave(self, person: str) -> None:
        """Schickt eine nach Hause, auch ohne Feierabend.

        Wirft `NotNowError`, wenn dabei etwas verloren ginge."""
        with self._lock:
            _, member = self._find(person)
            self._send_home(member, self._state(), tries=1)

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer hat die Nachricht zurückgenommen: Der Feierabend gilt nicht mehr für sie. Las
        sie davor schon eine, gilt die weiter."""
        with self._lock:
            for place in self._state().offices:
                evening = self._evening(place.office)
                told = evening.told.get(person) if evening else None
                if evening and told and told.letter == letter:
                    if told.heard:
                        left = evening.telling(person, replace(told, hurried=False))
                    else:
                        left = evening.forgetting(person)
                    self._keep(place.office.id, left if left.told else None)

    def let_go(self, notice: str) -> bool:
        """Der Nutzer hat gelesen, dass mehrere nicht gehen. `False`, wenn `notice` etwas anderes
        meint."""
        with self._lock:
            for place in self._state().offices:
                ways = [(member.person, member.homeward) for member in place.members]
                for each in staying(place.office, ways, self._leavings):
                    if each.id == notice:
                        for person in each.people:
                            known = replace(self._leavings[person.id], understood=True)
                            self._leavings[person.id] = known
                        self._changed()
                        return True
        return False

    def closed(self, office: str) -> None:
        """Das Büro ist aus der Liste. Wieder eröffnet ist es dasselbe, aber ohne Feierabend."""
        with self._lock:
            self._latest.pop(office, None)

    def tend(self) -> None:
        """Holt nach, was noch niemand hörte, schickt Fertige nach Hause und merkt, wann alle weg
        sind."""
        with self._lock:
            state = self._state()
            self._forget_old_leavings(state)
            for place in state.offices:
                if self._evening(place.office):
                    # Geht es in einem Büro nicht, kommen die anderen trotzdem dran.
                    with suppress(OSError, UnknownOfficeError):
                        self._tend(place, state)

    def _tend(self, place: OfficeState, state: State) -> None:
        evening = self._evening(place.office)
        if evening is None or place.office.evening != evening:
            return  # Der Stand kennt das Neueste noch nicht. Die nächste Runde kommt gleich.
        now = self._now()
        if self._meetings and self._meetings.welcome(place, evening) != evening:
            return  # Was daraus folgt, steht erst im nächsten Stand.
        here = {
            each.person.id for each in place.members if each.person.condition is not Condition.AWAY
        }
        if now - evening.begun > EXPIRES or (evening.over and here - set(evening.stays)):
            if self._meetings:
                self._meetings.forget(place.office.id, evening)
            self._keep(place.office.id, None)
            return
        if evening.over:
            return
        # Kurz nach dem Start fehlen noch Personen im Stand. Dann wäre niemand mehr da.
        known = is_known(state.closing)
        evening = self._notice(place, evening, here, known=known)
        evening = self._deliver(place, evening)
        if not known:
            return
        if self._meetings and self._meetings.step(place, evening) != evening:
            return  # Was daraus folgt, steht erst im nächsten Stand.
        if everyone_gone(evening, [member.person for member in place.members]):
            self._keep(place.office.id, replace(evening, over=now, stays=tuple(sorted(here))))
            return
        if evening.sends_home and not self._is_playing(place, evening):
            self._send_the_ready_home(place, evening, state)

    def _send_the_ready_home(self, place: OfficeState, evening: Evening, state: State) -> None:
        for member in place.members:
            told = evening.told.get(member.person.id)
            if told is None or told.without:
                continue  # Das kann neuer sein als der Stand.
            if member.homeward and goes_home(member.homeward):
                before = self._leavings.get(member.person.id)
                # Klappt es bei einer nicht, kommen die anderen trotzdem dran.
                with suppress(NotNowError, UnknownPersonError, NotSteerableError, OSError):
                    self._send_home(member, state, tries=before.tries + 1 if before else 1)
                    if evening.meeting:
                        return  # Nach dem Meeting geht einer nach dem anderen.

    def _is_playing(self, place: OfficeState, evening: Evening) -> bool:
        """Solange die Seite das Meeting zeigt, sitzen alle. Nach einem Neustart zeigt sie es nicht
        noch einmal; dann gehen sie eben etwas später."""
        meeting, review = evening.meeting, place.team.review if place.team else None
        if meeting is None or meeting.stage is not MeetingStage.HELD or review is None:
            return False
        end = self._clock() + min(plays_for(review), self._plays)
        return self._clock() < self._played.setdefault(place.office.id, end)

    def _notice(
        self, place: OfficeState, evening: Evening, here: Collection[str], *, known: bool
    ) -> Evening:
        """Merkt sich, wer gegangen ist. Kommt er wieder, hat ihn der Nutzer zurückgeholt: Dann
        bleibt er, bis der Nutzer etwas anderes sagt. `known`: Wer im Stand fehlt, ist auch weg."""
        people = {member.person.id: member.person for member in place.members}
        after = evening
        for identifier, told in evening.told.items():
            person, leaving = people.get(identifier), self._leavings.get(identifier)
            if person and identifier in here:
                if told.gone or (leaving and _restarted(person, leaving)):
                    self._leavings.pop(identifier, None)
                    after = after.telling(identifier, replace(told, gone=False, without=True))
            elif not told.gone and (person or known):
                after = after.telling(identifier, replace(told, gone=True))
        if after != evening:
            self._keep(place.office.id, after)
        return after

    def _send_home(self, member: Member, state: State, *, tries: int) -> None:
        person, found = member.person, member.homeward
        if found is None:
            raise UnknownPersonError
        if found.leaving:
            return
        if not is_known(state.closing):
            raise NotNowError(sentence("closing.unknown"))
        if found.missing:
            raise NotNowError(found.missing[0])
        if found.by_hand:
            raise NotNowError(sentence("evening.by_hand"))
        order = self._commands.leave(person.id)
        self._leavings[person.id] = Leaving(order, self._now(), min(tries, TRIES))
        self._changed()

    def _deliver(self, place: OfficeState, evening: Evening) -> Evening:
        """Schreibt allen, die es noch nicht gehört haben. Wen es nicht erreicht, der kommt in der
        nächsten Runde noch einmal dran."""
        people = {member.person.id: member.person for member in place.members}
        for identifier, told in evening.told.items():
            if not told.unsent:
                continue
            person = people.get(identifier)
            if person is None or person.condition is Condition.AWAY:
                continue
            letter = already_there(person, told)
            if letter is None:
                try:
                    letter = self._commands.write(identifier, told.text)
                except UnknownPersonError, NotSteerableError, OSError:
                    continue
            evening = evening.telling(identifier, replace(told, letter=letter))
            self._keep(place.office.id, evening)
        return evening

    def _tell_go_on(self, person: Person, told: Told, language: Language) -> None:
        if person.condition is Condition.AWAY or not self._take_back(person, told):
            return
        with suppress(UnknownPersonError, NotSteerableError):
            self._commands.write(person.id, speaking(language)(sentence("evening.go_on")))

    def _take_back(self, person: Person, told: Told) -> bool:
        """Zieht zurück, was sie noch nicht gelesen hat. Liefert, ob sie trotzdem schon vom
        Feierabend weiß."""
        return not recall(self._commands, person, told) or told.heard

    def _forget_old_leavings(self, state: State) -> None:
        """Wer gegangen ist oder seitdem wieder arbeitete, bei dem beginnt es von vorn."""
        now = self._now()
        people = {each.person.id: each.person for place in state.offices for each in place.members}
        for identifier, leaving in tuple(self._leavings.items()):
            person = people.get(identifier)
            gone = person is not None and person.condition is Condition.AWAY
            settled = now - leaving.at >= PATIENCE
            if gone or (settled and (person is None or person.since > leaving.at)):
                del self._leavings[identifier]

    def _keep(self, office: str, evening: Evening | None) -> None:
        self._attachments.change(office, lambda place: replace(place, evening=evening))
        self._latest[office] = evening
        self._changed()

    def _evening(self, office: Office) -> Evening | None:
        return self._latest.get(office.id, office.evening)

    def _office(self, office: str) -> OfficeState:
        found = (each for each in self._state().offices if each.office.id == office)
        if place := next(found, None):
            return place
        raise UnknownOfficeError

    def _find(self, person: str) -> tuple[OfficeState, Member]:
        for place in self._state().offices:
            for member in place.members:
                if member.person.id == person:
                    return place, member
        raise UnknownPersonError


def _is_reachable(person: Person) -> bool:
    here = person.condition is not Condition.AWAY
    return here and person.mailbox is not None and not person.mute


def _restarted(person: Person, leaving: Leaving) -> bool:
    """So schnell, dass sie zwischen zwei Runden nie weg war."""
    return person.terminal is not None and person.terminal.since > leaving.at


def _is_done(member: Member) -> bool:
    found = member.homeward
    return found is not None and not found.missing and not found.unclear and found.handed
