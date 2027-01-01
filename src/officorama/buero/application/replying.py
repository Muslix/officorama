"""Bringt die Antworten des Nutzers zu denen, die damit weiterarbeiten (docs/spec.md, Abschnitt 8,
und docs/adr/0071-antworten-zustellen.md)."""

import logging
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta
from functools import partial
from threading import Lock

from officorama.board.application.answers import letter, note_to_asker
from officorama.board.application.board import Board
from officorama.board.domain.delivery import (
    Delivery,
    Stand,
    back,
    blocked,
    dropped,
    reserved,
    seen,
    sent,
    told,
)
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.board.domain.replies import Reply, wanted_by
from officorama.buero.application.commands import Commands
from officorama.buero.domain.readings import Condition, Office, Person
from officorama.buero.domain.replying import (
    UNDELIVERABLE,
    as_actor,
    can_be_told,
    recipient,
    undeliverable,
)
from officorama.buero.domain.state import Readings
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, speaking
from officorama.steuerung.domain.post import (
    DeliveredError,
    Letter,
    NotSteerableError,
    UnknownLetterError,
)

logger = logging.getLogger(__name__)

TRY_AGAIN = timedelta(minutes=1)
"""So lange versucht es das Büro bei niemandem noch einmal, dem es eben nicht schreiben konnte."""
ON_THE_WAY = timedelta(minutes=2)
"""So lange darf jemand nach dem Start brauchen, bis das Büro ihn sieht."""
LISTED = timedelta(seconds=10)
"""Danach steht eine Nachricht im Stand. Fehlt sie dort, ist sie längst gelesen."""


class Replying:
    """Aus jedem Thread. Wo eine Antwort ist, steht immer erst am Board, dann geht etwas hinaus: So
    kommt sie genau einmal an, auch wenn das Programm dazwischen endet."""

    def __init__(
        self,
        board: Board,
        commands: Commands,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._board = board
        self._commands = commands
        self._readings = readings
        self._now = now
        self._lock = Lock()
        """Der Klick des Nutzers und die nächste Runde stellen nicht dieselbe zu."""
        self._unheard: dict[str, datetime] = {}
        """Wem sich zuletzt nicht schreiben ließ und wann."""
        self._unread: set[tuple[str, str]] = set()
        """Briefkasten und Kennung jeder Nachricht, die wir ungelesen sahen."""

    def tend(self) -> bool:
        """Eine Runde. `True`, wenn sich am Board etwas geändert hat."""
        readings, changed = self._readings(), False
        for office in readings.offices:
            board = readings.at_board.get(office.id)
            for reply in board.replies if board else ():
                changed |= self._tended(office, reply, readings)
        return changed

    def deliver(self, office: str, number: int) -> None:
        """Gleich nach dem Klick. Klappt es nicht, versucht es die nächste Runde."""
        readings = self._readings()
        place = next((each for each in readings.offices if each.id == office), None)
        with suppress(BoardError):
            for reply in self._board.replying.pending(office) if place else ():
                if place and reply.number == number:
                    self._tended(place, reply, readings)

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog eine Nachricht zurück. War es eine Antwort, steht sie nur noch am
        Board."""
        for office in self._readings().offices:
            with suppress(BoardError, RefusedError):
                for reply in self._board.replying.pending(office.id):
                    to = reply.delivery.to
                    if to and (to.id, reply.delivery.letter) == (person, letter):
                        self._board.replying.move(office.id, reply, dropped)

    def let_go(self, notice: str) -> bool:
        """Der Nutzer hat gelesen, dass sich eine Antwort nicht zustellen lässt. `False`, wenn
        `notice` etwas anderes meint."""
        if not notice.startswith(f"{UNDELIVERABLE}:"):
            return False
        for office in self._readings().offices:
            for reply in self._board.replying.pending(office.id):
                if undeliverable(office.id, reply) == notice:
                    self._board.replying.move(office.id, reply, dropped)
                    return True
        return False

    def _tended(self, office: Office, reply: Reply, readings: Readings) -> bool:
        with self._lock:
            try:
                changed = self._follow(office, reply, readings)
                return changed or self._tell_asker(office, reply, readings)
            except BoardError:
                logger.warning("Antworten zustellen: Das Board ist gerade nicht zu beschreiben")
                return False

    def _follow(self, office: Office, reply: Reply, readings: Readings) -> bool:
        match reply.delivery.stand:
            case Stand.WAITING | Stand.BLOCKED:
                return self._send(office, reply, readings)
            case Stand.UNDERWAY:
                return self._look_for(office, reply, readings)
            case Stand.SENT if not reply.delivery.read:
                return self._look_after(office, reply, readings)
            case _:
                return False

    def _send(self, office: Office, reply: Reply, readings: Readings) -> bool:
        person, before = recipient(reply.wanted, office.id, readings.people), reply.delivery
        if person is None:
            return self._move(office, reply, back)
        actor, now = as_actor(person), self._now()
        if not can_be_told(person):
            if before.stand is Stand.BLOCKED and before.to and before.to.id == actor.id:
                return False
            return self._move(office, reply, lambda delivery: blocked(delivery, actor))
        if now - self._unheard.get(person.id, now - TRY_AGAIN) < TRY_AGAIN:
            return False
        if not self._move(office, reply, lambda delivery: reserved(delivery, actor, now)):
            return False
        try:
            if self._called_back(office, reply, readings):
                return True
            written = self._commands.write(person.id, _words(reply, office.language))
        except NotSteerableError, UnknownPersonError:
            return self._after(office, reply, lambda delivery: blocked(delivery, actor))
        except OSError:
            self._unheard[person.id] = now
            return self._after(office, reply, back)
        return self._sent(office, reply, person, written)

    def _sent(self, office: Office, reply: Reply, person: Person, written: str) -> bool:
        mailbox = person.mailbox or ""
        self._unread.add((mailbox, written))
        return self._after(office, reply, lambda delivery: sent(delivery, mailbox, written))

    def _look_for(self, office: Office, reply: Reply, readings: Readings) -> bool:
        """Vergeben, und wir wissen nicht, ob die Nachricht hinausging: Sie startet gerade damit,
        oder das Programm endete dazwischen."""
        person, patience = _person(reply.delivery, readings), ON_THE_WAY
        if person and person.mailbox and person.condition is not Condition.AWAY:
            found = next((each for each in person.letters if _is_letter_to(reply, each)), None)
            if found:
                return self._sent(office, reply, person, found.id)
            patience = LISTED
        # Ohne Blick in die Briefkästen weiß niemand, ob sie noch in einem liegt.
        if self._age(reply) < patience or self._commands.post() is None:
            return False
        try:
            return self._called_back(office, reply, readings) or self._move(office, reply, back)
        except OSError:
            return False

    def _called_back(self, office: Office, reply: Reply, readings: Readings) -> bool:
        """Bevor sie an jemand anderen geht, verschwindet sie aus jedem Briefkasten, in dem sie noch
        ungelesen liegt. Ein Start wartet vielleicht lange auf den Nutzer, und wer dann doch kommt,
        läse sie sonst ein zweites Mal. `True`, wenn sie dort eben doch jemand las: Dann ist sie
        angekommen. Wirft `OSError`."""
        elsewhere = {each.mailbox for each in readings.people if each.office != office.id}
        for mailbox, letters in (self._commands.post() or {}).items():
            for each in letters if mailbox not in elsewhere else ():
                if not _is_letter_to(reply, each):
                    continue
                try:
                    self._commands.retract(mailbox, each.id)
                except DeliveredError:
                    return self._after(office, reply, partial(_read_in, mailbox, each.id))
                except UnknownLetterError, NotSteerableError:
                    continue  # Der Blick in die Briefkästen ist schon etwas her.
        return False

    def _look_after(self, office: Office, reply: Reply, readings: Readings) -> bool:
        """Wer geht, bevor er sie las, hat sie nie bekommen: Dann wartet sie wieder."""
        mailbox, written = key = reply.delivery.mailbox, reply.delivery.letter
        if self._commands.is_delivered(mailbox, written):
            return self._read(office, reply)
        person = _person(reply.delivery, readings)
        if person and person.condition is not Condition.AWAY and person.mailbox in (mailbox, None):
            if any(each.id == written and not each.delivered for each in person.letters):
                self._unread.add(key)
            elif person.mailbox and self._age(reply) >= LISTED:
                return self._read(office, reply)
            return False
        try:
            self._commands.retract(mailbox, written)
        except DeliveredError:  # Er hat sie eben doch gelesen.
            return self._read(office, reply)
        except OSError:
            return False
        except UnknownLetterError, NotSteerableError:
            # Den Briefkasten gibt es nicht mehr. Sahen wir sie nie ungelesen, war das Büro zu, als
            # er ging: Wer dann nachfolgt, liest sie im Einstieg, statt sie zweimal zu bekommen.
            if key not in self._unread:
                return self._read(office, reply)
        self._unread.discard(key)
        return self._move(office, reply, back)

    def _read(self, office: Office, reply: Reply) -> bool:
        self._unread.discard((reply.delivery.mailbox, reply.delivery.letter))
        return self._move(office, reply, seen)

    def _tell_asker(self, office: Office, reply: Reply, readings: Readings) -> bool:
        """Erst der Eintrag, dann der Hinweis. Er ist nur eine Auskunft: Erreicht er niemanden,
        steht die Antwort am Board."""
        delivery = reply.delivery
        if delivery.told or delivery.stand is Stand.UNDERWAY:
            return False
        # Ist sie inzwischen woanders, sagt es ihm die nächste Runde richtig.
        if not self._move(office, reply, lambda known: told(known) if known == delivery else known):
            return False
        person = recipient(wanted_by(reply.question.asked_by), office.id, readings.people)
        if person is None or not can_be_told(person):
            return True
        if delivery.to is None or delivery.to.id != person.id:
            with suppress(NotSteerableError, UnknownPersonError, OSError):
                words = speaking(office.language)(note_to_asker(reply))
                self._commands.hint(person.id, words)
        return True

    def _age(self, reply: Reply) -> timedelta:
        return self._now() - (reply.delivery.at or self._now())

    def _after(self, office: Office, reply: Reply, step: Callable[[Delivery], Delivery]) -> bool:
        """Nachdem sie vergeben ist: `reply` weiß davon noch nichts."""
        self._board.replying.move(office.id, reply, step)
        return True

    def _move(self, office: Office, reply: Reply, step: Callable[[Delivery], Delivery]) -> bool:
        """Ohne Änderung wird das Board nicht einmal gesperrt: Das hier geschieht alle paar
        Sekunden, solange eine Antwort wartet."""
        if step(reply.delivery) == reply.delivery:
            return False
        return self._board.replying.move(office.id, reply, step)


def _person(delivery: Delivery, readings: Readings) -> Person | None:
    to = delivery.to
    return next((each for each in readings.people if to and each.id == to.id), None)


def _read_in(mailbox: str, letter: str, delivery: Delivery) -> Delivery:
    return seen(sent(delivery, mailbox, letter))


def _words(reply: Reply, language: Language) -> str:
    return speaking(language)(letter(reply))


def _is_letter_to(reply: Reply, written: Letter) -> bool:
    """Auch, wenn der Nutzer inzwischen die Sprache des Büros umstellte."""
    since = reply.question.answered_at
    # Im Briefkasten stehen vielleicht nur ganze Sekunden.
    if written.quiet or since is None or written.written < since - timedelta(seconds=1):
        return False
    return written.text.split() in [_words(reply, each).split() for each in Language]
