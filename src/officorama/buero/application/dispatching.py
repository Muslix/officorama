"""Gibt wer frei ist die nächste Karte, auf Knopfdruck oder von selbst (docs/spec.md, Abschnitt 8,
und docs/adr/0050-aufgaben-zustellen.md). Eine Sitzung startet hier nie."""

import logging
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import Actor
from officorama.board.domain.dispatch import Dispatch, Out, Overtaken, Ready, fits
from officorama.board.domain.handing_in import whereabouts_of
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.same_files import (
    NO_WORK,
    Obstacles,
    Work,
    files_of,
    in_the_way,
    who_changes,
)
from officorama.board.domain.tally import Tally
from officorama.buero.application.commands import Commands
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.dispatching import (
    BREATH,
    Fate,
    Halt,
    NotFreeError,
    NothingNextError,
    busy_in,
    crew_in,
    fate,
    halt,
    is_free,
    letter_of,
    next_for,
    stopping,
    was_passed,
)
from officorama.buero.domain.freshening import goes_first
from officorama.buero.domain.freshness import Mode
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import UnknownOfficeError, spoken_in
from officorama.buero.domain.orphans import holding_up
from officorama.buero.domain.readings import Condition, Office, Person
from officorama.buero.domain.receiving import only_examiner
from officorama.buero.domain.same_files import LONGEST_WAIT, held_by_files, work_in
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, Sentence, sentence, speaking
from officorama.shared.roles import lead_of
from officorama.steuerung.domain.post import DeliveredError, NotSteerableError, UnknownLetterError

logger = logging.getLogger(__name__)

type Change = Callable[[OfficeDispatch], OfficeDispatch]

UNTIL_READ = timedelta(seconds=10)
"""Spätestens dann steht in der Liste der Büros, was der Nutzer wählte."""
STILL_NEWS = timedelta(hours=1)
"""So lange erfährt jemand noch, dass schon ein anderer geurteilt hat. Danach weiß er es längst."""


class Dispatching:
    """Aus jedem Thread. Der Stand hinkt nach, darum entscheidet das Board, ob eine Karte noch
    hinausgehen darf, und der Schalter wird vor jeder einzelnen neu gefragt."""

    def __init__(
        self,
        delivering: Delivering,
        commands: Commands,
        attachments: Attachments,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
        before: Callable[[str, int], Sentence | None] = lambda _person, _number: None,
        is_waiting: Callable[[str], bool] = lambda _: False,
    ) -> None:
        """`before`: was eine Person vor dieser Karte tun soll. `is_waiting`: siehe `Starting`."""
        self._is_waiting = is_waiting
        self._before = before
        self._delivering = delivering
        self._commands = commands
        self._attachments = attachments
        self._readings = readings
        self._now = now
        self._lock = Lock()
        """Wer ausschaltet, wartet höchstens auf eine Karte und holt die gleich wieder zurück."""
        self._chosen: dict[str, tuple[datetime, OfficeDispatch]] = {}
        """Was der Nutzer eben wählte und wann. Die Liste der Büros weiß es erst etwas später."""
        self._letters: dict[tuple[str, int], _Sent] = {}
        """Je Büro und Karte die letzte Nachricht dazu."""
        self._told: set[tuple[str, int, str]] = set()
        """Büro, Karte und wem wir schon sagten, dass ein anderer geurteilt hat: Lässt sich danach
        das Board nicht schreiben, hört er es nicht noch einmal."""
        self._passed: dict[str, datetime] = {}
        """Wen eine Karte nicht erreichte. Von selbst kommt erst wieder eine, wenn er seitdem
        etwas getan hat."""

    @property
    def passed(self) -> Mapping[str, datetime]:
        """Je Person, wann eine Karte sie zuletzt nicht erreichte."""
        return dict(self._passed)

    def tend(self) -> bool:
        """Eine Runde: erst nachsehen, was aus dem Zugestellten wurde, dann Neues zustellen.
        `True`, wenn sich am Board etwas geändert hat."""
        readings = self._readings()
        changed = False
        for office in readings.offices:
            board = readings.at_board.get(office.id)
            if board is None:
                continue
            try:
                changed |= self._settle(office.id, board, readings)
                changed |= self._call_off(office, board, readings)
                changed |= self._free_up(office.id, board, readings)
                ready = self._going_out(office, board)
                changed |= self._let_go(office, board, ready, readings)
                if ready:
                    changed |= self._escalate(office, ready, readings) or self._hand_out(
                        office, board, ready, readings
                    )
            except BoardError:
                logger.warning("Zustellen: Das Board ist gerade nicht zu beschreiben")
        return changed

    def give(self, person: str) -> int:
        """Der Knopf „Nächste Karte geben“. Hier zählt keine Grenze: Der Nutzer will es so."""
        readings, now = self._readings(), self._now()
        found = next((each for each in readings.people if each.id == person), None)
        if found is None:
            raise UnknownPersonError
        board = readings.at_board.get(found.office)
        if board is None:
            raise NothingNextError
        if not is_free(found, board, readings.helpers, now):
            raise NotFreeError
        crew, spared = crew_in(found.office, readings.people), self._spared(found, readings)
        card = next_for(found, board, crew, spared, _work(found.office, readings))
        if card is None:
            raise NothingNextError
        language = spoken_in(readings.offices, found.office)
        with self._lock:
            if not self._deliver(found, card, crew, spared, language, readings, by_hand=True):
                raise NothingNextError
            self._passed.pop(person, None)
        return card.number

    def reserve(self, person: str, number: int, *, alone: bool) -> bool:
        """Für das Weitermachen nach der Karte (docs/adr/0042): Es schreibt selbst, doch was
        hinausgeht, entscheidet auch dort das Board. `alone`: ohne Knopfdruck, dann gelten die
        Grenzen, wenn der Schalter an ist. `False`: Diese Karte bekommt sie jetzt nicht."""
        readings = self._readings()
        found = next((each for each in readings.people if each.id == person), None)
        if found is None:
            raise UnknownPersonError
        office = next((each for each in readings.offices if each.id == found.office), None)
        crew = crew_in(found.office, readings.people)
        me = next((actor for actor in crew if actor.id == person), None)
        if office is None or me is None:
            return False
        with self._lock:
            if alone and self._halt(office, readings) not in (None, Halt.OFF):
                return False
            if alone and holding_up(me.role, readings.orphans(office.id)) is not None:
                return False
            spared, work = self._choice(office).spared, _work(office.id, readings)

            def may_go(card: Ready, dispatch: Dispatch) -> bool:
                return not (alone and stopping(card, person, dispatch, work))

            return self._delivering.deliver(office.id, number, me, crew, spared, may_go)

    def sent(self, person: str, number: int, letter: str) -> None:
        """Nach `reserve`: Mit dieser Nachricht wurde sie geweckt."""
        found = next((each for each in self._readings().people if each.id == person), None)
        if found:
            self._letters[found.office, number] = _Sent(person, letter, self._now())

    def release(self, person: str, number: int) -> None:
        """Nach `reserve`, wenn sie doch nicht geweckt wurde."""
        found = next((each for each in self._readings().people if each.id == person), None)
        if found:
            with suppress(BoardError):  # Dann merkt es die nächste Runde.
                self._delivering.withdrawn(found.office, number, person)

    def choose(self, office: str, change: Change) -> None:
        """Wirkt sofort, noch bevor es gespeichert ist. Was noch niemand gelesen hat, kommt beim
        Ausschalten und zum Feierabend zurück."""
        place = next((each for each in self._readings().offices if each.id == office), None)
        if place is None:
            raise UnknownOfficeError
        before = self._choice(place)
        new = change(before)
        self._chosen[office] = self._now(), new
        with self._lock:
            try:
                self._attachments.change(office, lambda each: replace(each, dispatch=new))
            except Exception:
                self._chosen[office] = self._now(), before
                raise
            if before.runs and not new.runs:
                self._take_back_all(office)

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        """`choose` für die Ansicht „Einstellungen“, die ein ganzes Büro ändert."""
        self.choose(office, lambda before: change(self._place(office, before)).dispatch)

    def _place(self, office: str, now: OfficeDispatch) -> Office:
        place = next(each for each in self._readings().offices if each.id == office)
        return replace(place, dispatch=now)

    def rest(self, office: str) -> None:
        """Feierabend. Ist es aus oder ruht es schon, ändert sich nichts."""
        self.choose(office, self._at_rest)

    def resume(self, office: str) -> None:
        self.choose(office, lambda before: replace(before, resting=None))

    def _at_rest(self, before: OfficeDispatch) -> OfficeDispatch:
        return replace(before, resting=self._now()) if before.runs else before

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog eine Nachricht zurück. Ging es um eine Karte, ist auch sie wieder da."""
        for (office, number), sent in list(self._letters.items()):
            if (sent.person, sent.letter) == (person, letter):
                self._passed[person] = self._now()
                with suppress(BoardError):  # Dann merkt es die nächste Runde.
                    self._delivering.withdrawn(office, number, person)

    def _going_out(self, office: Office, board: Tally) -> tuple[Ready, ...]:
        """Was von selbst hinausgehen darf. Eine Karte, die vom Zusammenführen zurückkommt, gehört
        zur Merge-Schlange: Auch wer sonst jede selbst verteilt, hat sie mit ihr eingeschaltet."""
        choice = self._choice(office)
        if choice.runs:
            return board.dispatch.ready
        if choice.resting or office.evening or not office.merging.alone:
            return ()
        return tuple(card for card in board.dispatch.ready if card.bounced)

    def _choice(self, office: Office) -> OfficeDispatch:
        at, chosen = self._chosen.get(office.id, (None, office.dispatch))
        return chosen if at and self._now() - at < UNTIL_READ else office.dispatch

    def _spared(self, person: Person, readings: Readings) -> Collection[str]:
        office = next((each for each in readings.offices if each.id == person.office), None)
        return self._choice(office).spared if office else ()

    def _settle(self, office: str, board: Tally, readings: Readings) -> bool:
        people = {person.id: person for person in readings.people}
        changed = False
        for out in board.dispatch.out:
            person = people.get(out.to.id)
            known = self._known(office, out)
            letter = letter_of(out, person, known) if person else None
            what = fate(out, person, letter, readings.helpers, self._now())
            if what is Fate.LEFT:
                changed |= self._delivering.left(office, out.number, out.to.id)
            elif what is Fate.BACK and not (person is None and self._is_waiting(out.to.id)):
                if person and not person.pause:
                    self._passed[person.id] = self._now()
                gone = person is None or person.condition is Condition.AWAY or letter is None
                name = letter.id if letter else known
                changed |= self._take_back(office, out, name, anyway=gone)
        return changed

    def _call_off(self, office: Office, board: Tally, readings: Readings) -> bool:
        """Ein anderer hat geurteilt: Was noch niemand gelesen hat, kommt zurück, wer es schon las,
        erfährt es."""
        people = {person.id: person for person in readings.people}
        changed = False
        for late in board.dispatch.overtaken:
            person = people.get(late.out.to.id)
            if person is None or person.condition is Condition.AWAY:
                continue
            if self._now() - late.at < STILL_NEWS:
                changed |= self._stands_down(office, late, person)
        return changed

    def _free_up(self, office: str, board: Tally, readings: Readings) -> bool:
        """Was für jemanden ist, der Prüfer wurde oder es schon war: Er bekäme es nie."""
        out = {each.number for each in board.dispatch.out}
        changed = False
        for number, meant in board.personal:
            if meant.person and number not in out and only_examiner(meant, readings.people):
                changed |= self._delivering.to_nobody(office, number, meant.person)
        return changed

    def _stands_down(self, office: Office, late: Overtaken, person: Person) -> bool:
        number, read = late.out.number, False
        known = self._known(office.id, late.out)
        letter = letter_of(late.out, person, known)
        try:
            if name := letter.id if letter else known:
                self._commands.withdraw(person.id, name)
        except DeliveredError:
            read = True
        except UnknownLetterError:
            pass  # Es gibt nichts mehr, was jemand lesen könnte.
        except NotSteerableError, UnknownPersonError, OSError:
            return False  # Die nächste Runde versucht es wieder.
        if read and not self._tell(office, late, person):
            return False
        done = self._delivering.recalled(office.id, number, person.id, read=read)
        self._told.discard((office.id, number, person.id))
        return done

    def _tell(self, office: Office, late: Overtaken, person: Person) -> bool:
        key = office.id, late.out.number, person.id
        if key not in self._told:
            who = sentence("cards.the_user") if late.by.is_user else late.by.name
            words = sentence("dispatch.overtaken", number=str(late.out.number), who=who)
            try:
                self._commands.hint(person.id, speaking(office.language)(words))
            except NotSteerableError, UnknownPersonError, OSError:
                return False
            self._told.add(key)
        return True

    def _escalate(self, office: Office, ready: Sequence[Ready], readings: Readings) -> bool:
        """Was zu oft liegen blieb oder zurückkam, soll die Leitung ansehen."""
        crew = crew_of(office, readings.teams.get(office.id))
        lead = lead_of(row.role for row in crew.rows)
        changed = False
        for card in ready:
            if card.troubled and not card.with_lead:
                changed |= self._delivering.to_lead(office.id, card.number, lead)
            elif (
                card.held_back
                and self._now() - card.held_back >= LONGEST_WAIT
                and (files := files_of(self._held_by(card, office, readings)))
            ):
                changed |= self._delivering.waited(office.id, card.number, files, lead)
        return changed

    def _let_go(
        self, office: Office, board: Tally, ready: Sequence[Ready], readings: Readings
    ) -> bool:
        """Was nicht mehr auf Dateien wartet, oder nicht nur darauf: Nachts und am Wochenlimit ginge
        ohnehin nichts hinaus."""
        changed = False
        for card in board.dispatch.ready:
            if card.held_back is None:
                continue
            if not (card in ready and self._waits_only_for_files(card, office, readings)):
                changed |= self._delivering.let_go(office.id, card.number)
        return changed

    def _waits_only_for_files(self, card: Ready, office: Office, readings: Readings) -> bool:
        """Arbeiten gerade genug, zählt es trotzdem: Das ist bald vorbei."""
        now = self._halt(office, readings, bounced=bool(card.bounced))
        return now in (None, Halt.FULL) and bool(self._held_by(card, office, readings))

    def _held_by(self, card: Ready, office: Office, readings: Readings) -> Obstacles:
        """Mit dem Board von jetzt: In derselben Runde ging vielleicht schon eine hinaus."""
        return held_by_files(
            card,
            crew_in(office.id, readings.people),
            self._delivering.look(office.id),
            _work(office.id, readings),
            self._choice(office).spared,
        )

    def _hand_out(
        self, office: Office, board: Tally, ready: Sequence[Ready], readings: Readings
    ) -> bool:
        now = self._now()
        crew, spared = crew_in(office.id, readings.people), self._choice(office).spared
        waiting = self._going_first(office, readings)
        orphans = readings.orphans(office.id)
        # Wer am längsten nichts zu tun hat, zuerst.
        free = sorted(
            (
                person
                for person in readings.people
                if person.office == office.id
                and is_free(person, board, readings.helpers, now)
                and now - person.since >= BREATH
                and not self._was_passed(person)
                and person.id not in waiting
                # Vielleicht arbeitet sie schon an der Karte, die noch bei der Sitzung davor hängt.
                and holding_up(person.role, orphans) is None
            ),
            key=lambda person: person.since,
        )
        changed, work = False, _work(office.id, readings)
        for card in ready:
            able = [each for each in free if _fits(card, each, crew, spared)]
            # Blieb sie auch bei der Leitung liegen, muss der Nutzer sie ansehen.
            if not able or card.troubled:
                continue
            if card.waived or card.checking:
                person = able[0]
            else:
                now_at = self._delivering.look(office.id)
                person = next((p for p in able if not in_the_way(card, p.id, now_at, work)), None)
            if person is None:
                if not card.held_back and self._waits_only_for_files(card, office, readings):
                    files = files_of(self._held_by(card, office, readings))
                    changed |= self._delivering.held_back(office.id, card.number, files)
                continue
            with self._lock:
                if self._halt(office, readings, bounced=bool(card.bounced)):
                    break
                changed |= self._deliver(person, card, crew, spared, office.language, readings)
            free.remove(person)
        return changed

    def _halt(self, office: Office, readings: Readings, *, bounced: bool = False) -> Halt | None:
        """Wer eben erst etwas bekam, zählt schon mit, darum fragt es das Board noch einmal.
        `bounced`: siehe `_going_out`. Die Grenzen gelten auch dann."""
        limits = readings.limits.at(self._now()) if readings.limits else None
        busy = busy_in(office.id, readings.people, self._delivering.look(office.id))
        choice = self._choice(office)
        if bounced and office.merging.alone:
            choice = replace(choice, on=True)
        return halt(choice, limits, len(busy))

    def _going_first(self, office: Office, readings: Readings) -> set[str]:
        """Wer gleich von selbst mit leerem Kontext weitermacht."""
        if office.freshness.mode is not Mode.ALONE:
            return set()
        now = self._now()
        return {
            member.person.id
            for each in assemble(now, readings, ()).offices
            if each.office.id == office.id
            for member in each.members
            if goes_first(member.person, office, member.freshness, now)
        }

    def _was_passed(self, person: Person) -> bool:
        if was_passed(person, self._passed.get(person.id)):
            return True
        self._passed.pop(person.id, None)
        return False

    def _deliver(
        self,
        person: Person,
        card: Ready,
        crew: tuple[Actor, ...],
        spared: Collection[str],
        language: Language,
        readings: Readings,
        *,
        by_hand: bool = False,
    ) -> bool:
        """Erst der Eintrag, dann die Nachricht: Endet das Programm dazwischen, ging nichts
        hinaus, und die Karte kommt von selbst zurück. `by_hand`: Der Nutzer will es, auch wenn
        jemand dieselben Dateien ändert. Dann sagt es ihr die Nachricht."""
        me, work = _me(person, crew), _work(person.office, readings)
        found: list[Obstacles] = []

        def may_go(fresh: Ready, dispatch: Dispatch) -> bool:
            found.append(in_the_way(fresh, person.id, dispatch, work))
            return by_hand or not stopping(fresh, person.id, dispatch, work)

        if not self._delivering.deliver(person.office, card.number, me, crew, spared, may_go):
            return False
        number, title = str(card.number), card.title
        if card.bounced:  # Dass sie erst aufholen soll, steht schon im Grund.
            why = sentence("dispatch.bounced", number=number, title=title, why=card.bounced)
            text = speaking(language)(why)
        else:
            kind = "dispatch.to_check" if card.checking else "dispatch.to_build"
            if card.waived and card.with_lead:
                kind = "dispatch.waited"
            words = sentence(kind, number=number, title=title)
            text = _with_first(words, self._before(person.id, card.number), language)
            if card.handed_in:
                text += f"\n\n{speaking(language)(whereabouts_of(card.handed_in))}"
        if found[0]:
            beware = sentence("dispatch.beware", who=who_changes(found[0]))
            text += f"\n\n{speaking(language)(beware)}"
        try:
            letter = self._commands.write(person.id, text)
        except NotSteerableError, UnknownPersonError, OSError:
            self._passed[person.id] = self._now()
            self._delivering.withdrawn(person.office, card.number, person.id)
            return False
        self._letters[person.office, card.number] = _Sent(person.id, letter, self._now())
        return True

    def _known(self, office: str, out: Out) -> str | None:
        """Die Kennung der Nachricht zu genau dieser Zustellung. Ging die Karte früher schon einmal
        hinaus, zählt die Nachricht von damals nicht."""
        sent = self._letters.get((office, out.number))
        mine = sent and sent.person == out.to.id and sent.at >= out.since
        return sent.letter if sent and mine else None

    def _take_back_all(self, office: str) -> None:
        people = {person.id: person for person in self._readings().people}
        with suppress(BoardError):  # Dann holt sie die nächste Runde zurück, wenn niemand liest.
            for out in self._delivering.look(office).out:
                person = people.get(out.to.id)
                known = self._known(office, out)
                letter = letter_of(out, person, known) if person else None
                if name := known or (letter.id if letter else None):
                    self._take_back(office, out, name)

    def _take_back(
        self, office: str, out: Out, letter: str | None, *, anyway: bool = False
    ) -> bool:
        """Was schon gelesen ist, bleibt: Dann ist die Karte wirklich dort. `anyway`: auch dann
        nicht, etwa weil die Sitzung nicht mehr da ist."""
        if letter:
            try:
                self._commands.withdraw(out.to.id, letter)
            except DeliveredError, OSError:
                if not anyway:
                    return False
            except UnknownLetterError, NotSteerableError, UnknownPersonError:
                pass  # Es gibt nichts mehr, was jemand lesen könnte.
        return self._delivering.withdrawn(office, out.number, out.to.id)


@dataclass(frozen=True, slots=True)
class _Sent:
    person: str
    letter: str
    at: datetime


def _work(office: str, readings: Readings) -> Work:
    place = next((each for each in readings.offices if each.id == office), None)
    return work_in(place, readings.checkouts.get(office), readings.people) if place else NO_WORK


def _with_first(words: Sentence, first: Sentence | None, language: Language) -> str:
    say = speaking(language)
    return f"{say(words)}\n\n{say(first)}" if first else say(words)


def _me(person: Person, crew: tuple[Actor, ...]) -> Actor:
    return next(actor for actor in crew if actor.id == person.id)


def _fits(card: Ready, person: Person, crew: tuple[Actor, ...], spared: Collection[str]) -> bool:
    return fits(card, _me(person, crew), crew, spared)
