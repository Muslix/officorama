"""Gibt weiter, was nach einem Meeting beschlossen ist: leise in den Briefkasten derer, für die es
gilt (docs/adr/0077-meeting-mit-moderator.md). Wer später kommt, liest es in seinem Einstieg.

Gemessen wird erst, wenn jemand die Regel kennt. Darum trägt es erst ein, was wirklich ankam.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.domain.actors import Actor
from officorama.board.domain.reforms import Reform
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.board.domain.rule import Rule, Standing
from officorama.board.domain.tally import Tally
from officorama.board.domain.wording import as_sentence
from officorama.buero.application.commands import Commands
from officorama.buero.domain.dispatching import crew_in
from officorama.buero.domain.offices import spoken_in
from officorama.buero.domain.readings import Person
from officorama.buero.domain.state import Readings
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, sentence, speaking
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
class _News:
    """Was jemand über eine Änderung hören soll."""

    office: str
    number: int
    person: Actor
    valid: bool
    """Falsch: dass sie nicht mehr gilt."""


@dataclass(frozen=True, slots=True)
class _Sent:
    mailbox: str
    letter: str


class Ruling:
    """`tend` ruft immer derselbe Thread."""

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
        self._sent: dict[_News, _Sent] = {}
        """Was unterwegs ist."""
        self._spared: set[_News] = set()
        """Das wollte der Nutzer nicht. In ihrem Einstieg steht es trotzdem. Das Board merkt es sich
        auch, der Stand weiß es aber erst etwas später."""
        self._unheard: dict[str, datetime] = {}
        """Wem sich zuletzt nicht schreiben ließ und wann."""

    def tend(self) -> bool:
        """Eine Runde. `True`, wenn sich am Board etwas geändert hat."""
        with self._lock:
            readings, changed = self._readings(), False
            now = self._now()
            self._unheard = {who: at for who, at in self._unheard.items() if now - at < TRY_AGAIN}
            people = {person.id: person for person in readings.people}
            try:
                for office in readings.offices:
                    board = readings.at_board.get(office.id)
                    if board and board.rules:
                        changed |= self._tend(office.id, board, people, readings)
            except BoardError:
                logger.warning("Regeln weitergeben: Das Board ist gerade nicht zu beschreiben")
            return changed

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog eine Nachricht zurück."""
        with self._lock:
            for news, sent in tuple(self._sent.items()):
                if (news.person.id, sent.letter) == (person, letter):
                    del self._sent[news]
                    self._spared.add(news)
                    with suppress(BoardError):  # Dann gilt es, bis das Programm neu startet.
                        self._forgo(news)

    def _forgo(self, news: _News) -> None:
        meetings = self._board.meetings
        forgo = meetings.spare if news.valid else meetings.told_off
        forgo(news.office, news.number, news.person.id)

    def _tend(
        self, office: str, board: Tally, people: dict[str, Person], readings: Readings
    ) -> bool:
        crew = crew_in(office, readings.people)
        wanted = dict[_News, Reform]()
        for reform, rule in [(each, each.rule) for each in board.rules if each.rule]:
            wanted |= dict.fromkeys(_news_of(office, reform, rule, crew), reform)
        for news, reform in wanted.items():
            if news not in self._sent and (known := _letter_about(reform, news, people)):
                self._sent[news] = known  # Von vor einem Neustart.
        # Wer eben erst als Leser eingetragen wurde, steht im Stand noch nicht so da.
        settled = {
            news
            for news in [each for each in self._sent if each.office == office]
            if self._follow(news, needed=news in wanted)
        }
        for news, reform in wanted.items():
            person = people[news.person.id]
            deaf = person.mute or person.id in self._unheard
            if not deaf and news not in {*self._sent, *self._spared, *settled}:
                words = _words(reform, spoken_in(readings.offices, office), valid=news.valid)
                self._tell(news, person, words)
        return bool(settled)

    def _follow(self, news: _News, *, needed: bool) -> bool:
        """Ob sie es gelesen hat. `needed` falsch: Es stimmt nicht mehr, oder sie ist gegangen."""
        sent = self._sent[news]
        if not self._commands.is_delivered(sent.mailbox, sent.letter):
            if needed:
                return False
            try:
                self._commands.retract(sent.mailbox, sent.letter)
            except OSError:
                return False  # Die nächste Runde versucht es wieder.
            except UnknownLetterError, NotSteerableError:
                pass  # Den Briefkasten gibt es nicht mehr.
            except DeliveredError:  # Sie hat es eben doch gelesen.
                return self._learn(news)
            del self._sent[news]
            return False
        return self._learn(news)

    def _learn(self, news: _News) -> bool:
        meetings = self._board.meetings
        try:
            if news.valid:
                meetings.reach(news.office, news.number, (news.person,))
            else:
                meetings.told_off(news.office, news.number, news.person.id)
        except RefusedError:
            pass  # `board.db` ist eben neu. Der Stand weiß es nur noch nicht.
        del self._sent[news]
        return True

    def _tell(self, news: _News, person: Person, words: str) -> None:
        try:
            letter = self._commands.hint(person.id, words)
        except NotSteerableError, UnknownPersonError, OSError:
            self._unheard[person.id] = self._now()
        else:
            self._sent[news] = _Sent(person.mailbox or "", letter)


def _news_of(office: str, reform: Reform, rule: Rule, crew: tuple[Actor, ...]) -> Iterator[_News]:
    owed = {each.id for each in rule.owed} if rule.standing is Standing.DROPPED else set[str]()
    for actor in crew:
        if rule.lacks(actor) and actor.id not in rule.spared:
            yield _News(office, reform.number, actor, valid=True)
        elif actor.id in owed:
            yield _News(office, reform.number, actor, valid=False)


def _letter_about(reform: Reform, news: _News, people: dict[str, Person]) -> _Sent | None:
    """Am Text erkannt, auch wenn der Nutzer inzwischen die Sprache des Büros umstellte."""
    person = people[news.person.id]
    texts = {_words(reform, language, valid=news.valid) for language in Language}
    found = (each for each in person.letters if each.quiet and each.text in texts)
    letter = next(found, None)
    return _Sent(person.mailbox or "", letter.id) if letter else None


def _words(reform: Reform, language: Language, *, valid: bool) -> str:
    """In der Sprache des Büros. Es ist keine Nachricht des Nutzers, auch wenn er es bestätigte."""
    decided = reform.rule and reform.rule.decided
    by_user = decided is None or decided.who.is_user
    key = ("rule.hint" if by_user else "rule.hint_by_lead") if valid else "rule.over"
    said = sentence(key, change=as_sentence(reform.change), number=str(reform.number))
    return without_password(speaking(language)(said))
