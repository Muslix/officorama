"""Bringt Beiträge, die jemanden jetzt betreffen, in dessen Briefkasten (docs/spec.md, Abschnitt 8,
und docs/adr/0057-beitraege.md). Geweckt wird dafür niemand."""

import logging
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.application.wordings import hint
from officorama.board.domain.actors import Actor
from officorama.board.domain.observations import Observation
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.buero.application.commands import Commands
from officorama.buero.domain.dispatching import crew_in
from officorama.buero.domain.offices import spoken_in
from officorama.buero.domain.readings import Condition
from officorama.buero.domain.state import Readings
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, speaking
from officorama.steuerung.domain.post import (
    DeliveredError,
    NotSteerableError,
    UnknownLetterError,
    without_password,
)

logger = logging.getLogger(__name__)

TRY_AGAIN = timedelta(minutes=1)
"""So lange versucht es das Büro bei niemandem noch einmal, dem es eben nicht schreiben konnte."""


@dataclass(frozen=True, slots=True)
class _Sent:
    """Ein Hinweis, der noch ungelesen im Briefkasten liegt."""

    office: str
    number: int
    person: str
    mailbox: str
    letter: str


@dataclass(frozen=True, slots=True)
class _Due:
    """Was am Board noch einzutragen ist: `person` hat den Beitrag nicht bekommen."""

    office: str
    number: int
    person: str
    withdrawn: bool = False
    """Weil der Nutzer den Hinweis zurückzog. Dann ist der Beitrag geschlossen."""


class Distributing:
    """`tend` ruft immer derselbe Thread. An wen etwas geht, entscheidet das Board: Fragt eine
    Sitzung im selben Augenblick selbst nach, bekommt sie es nur einmal."""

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
        """Der Nutzer zieht etwas zurück, während `tend` läuft."""
        self._sent: list[_Sent] = []
        self._due: list[_Due] = []
        """Bleibt stehen, solange das Board nicht zu beschreiben ist."""
        self._letters: set[tuple[str, str]] = set()
        """Briefkasten und Kennung jedes Hinweises, den wir schon kennen, auch der erledigten."""
        self._looked: dict[str, int] = {}
        """Je Büro, bei welchem Stand des Boards wir zuletzt nach Geschlossenem sahen."""
        self._unheard: dict[str, datetime] = {}
        """Wem sich zuletzt nicht schreiben ließ und wann."""

    def tend(self) -> bool:
        """Eine Runde. `True`, wenn sich am Board etwas geändert hat."""
        with self._lock:
            readings, changed = self._readings(), False
            try:
                changed |= self._settle()
                self._recall(readings)
                changed |= self._look_after(readings)
                changed |= self._take_back(readings)
                for office in readings.offices:
                    board = readings.at_board.get(office.id)
                    crew = self._reachable(office.id, readings) if board and board.waiting else ()
                    for each in board.waiting if board and crew else ():
                        changed |= self._distribute(office.id, each, crew, readings)
            except BoardError:
                logger.warning("Verteilen: Das Board ist gerade nicht zu beschreiben")
            return changed

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog eine Nachricht zurück. War es ein Hinweis, ist der Beitrag geschlossen."""
        with self._lock:
            with suppress(BoardError):
                self._recall(self._readings())
            for sent in tuple(self._sent):
                if (sent.person, sent.letter) == (person, letter):
                    self._sent.remove(sent)
                    self._due.append(_Due(sent.office, sent.number, person, withdrawn=True))
            with suppress(BoardError):  # Dann trägt es die nächste Runde ein.
                self._settle()

    def _settle(self) -> bool:
        changed = False
        while self._due:
            due, observing = self._due[0], self._board.observing
            learns = observing.withdrawn if due.withdrawn else observing.missed
            with suppress(RefusedError):  # `board.db` kann inzwischen neu sein.
                learns(due.office, due.number, due.person)
                changed = True
            del self._due[0]
        return changed

    def _recall(self, readings: Readings) -> None:
        """Was vor einem Neustart hinausging und noch ungelesen ist, erkennt das Büro am Text, auch
        wenn der Nutzer inzwischen die Sprache des Büros umstellte."""
        for person in readings.people:
            for letter in person.letters if person.mailbox else ():
                key = (person.mailbox or "", letter.id)
                if not letter.quiet or letter.delivered or key in self._letters:
                    continue
                for each in self._board.observing.every(person.office):
                    got = any(reached.who.id == person.id for reached in each.reached)
                    if got and letter.text in {_words(each, language) for language in Language}:
                        self._sent.append(_Sent(person.office, each.number, person.id, *key))
                        break
                self._letters.add(key)

    def _look_after(self, readings: Readings) -> bool:
        """Wer geht, bevor er es las, hat es nie erfahren: Dann wartet der Beitrag wieder."""
        people = {person.id: person for person in readings.people}
        for sent in tuple(self._sent):
            if not self._commands.is_delivered(sent.mailbox, sent.letter):
                person = people.get(sent.person)
                # Ohne Briefkasten war er nur gerade nicht zu lesen.
                if (
                    person
                    and person.condition is not Condition.AWAY
                    and person.mailbox in (sent.mailbox, None)
                ):
                    continue
                # Vielleicht fehlte er nur kurz in der Liste. Läge der Hinweis noch da, bekäme er
                # ihn dann zweimal.
                self._retract(sent)
            else:
                self._sent.remove(sent)
        return self._settle()

    def _retract(self, sent: _Sent) -> bool:
        """`False`, wenn es gerade nicht geht. Dann bleibt alles, wie es ist."""
        try:
            self._commands.retract(sent.mailbox, sent.letter)
        except OSError:
            return False
        except DeliveredError:  # Er hat ihn eben doch gelesen.
            self._sent.remove(sent)
            return True
        except UnknownLetterError, NotSteerableError:
            pass  # Den Briefkasten gibt es nicht mehr.
        self._sent.remove(sent)
        self._due.append(_Due(sent.office, sent.number, sent.person))
        return True

    def _take_back(self, readings: Readings) -> bool:
        """Was inzwischen geschlossen ist, soll niemand mehr lesen."""
        for office in {sent.office for sent in self._sent}:
            board = readings.at_board.get(office)
            if board is None or self._looked.get(office) == board.change:
                continue
            closed = {each.number for each in self._board.observing.every(office) if each.closed}
            late = [each for each in self._sent if each.office == office and each.number in closed]
            # Erst alle versuchen: Klemmt einer, gehen die anderen trotzdem.
            out = [self._retract(sent) for sent in late]
            if all(out):
                self._looked[office] = board.change
        return self._settle()

    def _reachable(self, office: str, readings: Readings) -> tuple[Actor, ...]:
        now = self._now()
        self._unheard = {who: at for who, at in self._unheard.items() if now - at < TRY_AGAIN}
        # Bei wem sich die Hooks nicht melden, käme nichts an.
        mute = {person.id for person in readings.people if person.mute}
        return tuple(
            actor
            for actor in crew_in(office, readings.people)
            if actor.id not in self._unheard and actor.id not in mute
        )

    def _distribute(
        self, office: str, observation: Observation, crew: tuple[Actor, ...], readings: Readings
    ) -> bool:
        """Erst der Eintrag, dann der Hinweis: So kommt er nie zweimal an."""
        try:
            reached = self._board.observing.reach(office, observation.number, crew)
        except RefusedError:
            return True  # `board.db` ist eben neu. Der Stand weiß es nur noch nicht.
        words = _words(observation, spoken_in(readings.offices, office))
        mailboxes = {person.id: person.mailbox or "" for person in readings.people}
        for actor in reached:
            try:
                letter = self._commands.hint(actor.id, words)
            except NotSteerableError, UnknownPersonError, OSError:
                self._unheard[actor.id] = self._now()
                self._due.append(_Due(office, observation.number, actor.id))
            else:
                key = (mailboxes[actor.id], letter)
                self._letters.add(key)
                self._sent.append(_Sent(office, observation.number, actor.id, *key))
        self._settle()
        return bool(reached)


def _words(observation: Observation, language: Language) -> str:
    """In der Sprache des Büros, und nie mit etwas, das nach ihm aussieht."""
    return without_password(speaking(language)(hint(observation)))
