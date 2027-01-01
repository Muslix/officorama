"""Sagt laufenden Sitzungen leise, was sich an ihren Arbeitsregeln änderte, und der Leitung, wie
viele zugleich arbeiten sollen (docs/adr/0078-arbeitsregeln-am-board.md).

Was jemand weiß, steht am Board. Der Unterschied dazu ist, was er noch hören muss: So überlebt es
einen Neustart. Zweimal hört es nur, wer es las, während das Büro zu war: Ob das Gespräch danach neu
begann, weiß dann niemand, und lieber zweimal als gar nicht. Auch was nicht in seinen
Einstieg passte, kommt so.
"""

import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.application.principles import pace_in_words
from officorama.board.domain.actors import Actor
from officorama.board.domain.guidelines import (
    NOTHING_HEARD,
    Guideline,
    Heard,
    News,
    Pace,
    news_for,
)
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.tally import Tally
from officorama.buero.application.commands import Commands
from officorama.buero.domain.dispatching import crew_in
from officorama.buero.domain.offices import spoken_in
from officorama.buero.domain.readings import Office, Person
from officorama.buero.domain.state import Readings
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, Say, sentence, speaking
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
    office: str
    actor: Actor
    news: News | None
    """`None`: von vor einem Neustart, und inzwischen gilt etwas anderes."""
    heard: Heard
    """Was sie wusste, als er geschrieben wurde."""
    mailbox: str
    letter: str


class Guiding:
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
        self._sent: dict[str, _Sent] = {}
        """Je Person der eine Hinweis, der unterwegs ist."""
        self._learned: dict[str, int] = {}
        """Je Person, bei welchem Stand des Boards sie zuletzt etwas las: Der weiß es noch nicht."""
        self._unheard: dict[str, datetime] = {}
        """Wem sich zuletzt nicht schreiben ließ und wann."""

    def tend(self) -> bool:
        """Eine Runde. `True`, wenn sich am Board etwas geändert hat."""
        with self._lock:
            readings, changed, now = self._readings(), False, self._now()
            self._unheard = {who: at for who, at in self._unheard.items() if now - at < TRY_AGAIN}
            try:
                for office in readings.offices:
                    board = readings.at_board.get(office.id)
                    # Von selbst entsteht hier kein Board: Fehlt es, soll der Nutzer es merken.
                    if board and board.change:
                        changed |= self._note_pace(office, board)
                        changed |= self._tend(office.id, board, readings)
            except BoardError:
                logger.warning("Arbeitsregeln: Das Board ist gerade nicht zu beschreiben")
            return changed

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog eine Nachricht zurück. Dieselben Regeln schickt das Büro nicht noch
        einmal, im Einstieg stehen sie trotzdem."""
        with self._lock:
            sent = self._sent.get(person)
            if sent and sent.letter == letter and sent.news:
                del self._sent[person]
                board = self._readings().at_board.get(sent.office)
                self._learned[person] = board.change if board else 0
                with suppress(BoardError):
                    self._board.guidelines.spare(sent.office, sent.actor, sent.news)

    def _note_pace(self, office: Office, board: Tally) -> bool:
        pace = Pace(office.dispatch.on, office.dispatch.at_once)
        return board.pace != pace and self._board.guidelines.set_pace(office.id, pace)

    def _tend(self, office: str, board: Tally, readings: Readings) -> bool:
        people = {person.id: person for person in readings.people}
        say = speaking(spoken_in(readings.offices, office))
        crew = {actor.id: actor for actor in crew_in(office, readings.people)}
        changed = False
        for sent in [each for each in self._sent.values() if each.office == office]:
            if sent.actor.id not in crew:
                changed |= self._settle(sent, needed=False)
        for actor in crew.values():
            if self._learned.get(actor.id) == board.change:
                continue  # Der Stand ist noch der von davor.
            person = people[actor.id]
            heard = board.heard.get(actor.id, NOTHING_HEARD)
            news = news_for(actor, board.guidelines, heard, board.pace)
            if actor.id not in self._sent and (known := _letter_from_before(person)):
                same = known.text in {words(news, speaking(each)) for each in Language}
                self._sent[actor.id] = _Sent(
                    office, actor, news if same else None, heard, person.mailbox or "", known.id
                )
            sent = self._sent.get(actor.id)
            if sent and self._settle(sent, needed=sent.news == news):
                self._learned[actor.id] = board.change
                changed = True
                continue
            deaf = person.mute or person.id in self._unheard
            if not news or deaf or actor.id in self._sent:
                continue
            # Die Lesung kann älter sein als das, was eben eingetragen wurde. Dann wartet es auf die
            # nächste: Sonst käme noch einmal, was sie schon las oder der Nutzer zurückzog.
            if self._board.guidelines.known_to(office, actor) == heard:
                self._tell(office, actor, person, news, heard, words(news, say))
        return changed

    def _settle(self, sent: _Sent, *, needed: bool) -> bool:
        """Ob sie es gelesen hat und das Board es jetzt weiß. `needed` falsch: Es stimmt nicht mehr,
        oder sie ist gegangen."""
        if not self._commands.is_delivered(sent.mailbox, sent.letter):
            if needed:
                return False
            try:
                self._commands.retract(sent.mailbox, sent.letter)
            except OSError:
                return False  # Die nächste Runde versucht es wieder.
            except UnknownLetterError, NotSteerableError:
                pass  # Den Briefkasten gibt es nicht mehr.
            except DeliveredError:
                return self._learn(sent)  # Sie hat es eben doch gelesen.
            del self._sent[sent.actor.id]
            return False
        return self._learn(sent)

    def _learn(self, sent: _Sent) -> bool:
        learned = sent.news is not None and self._board.guidelines.heard(
            sent.office, sent.actor, sent.news, sent.heard
        )
        del self._sent[sent.actor.id]
        return learned

    def _tell(
        self, office: str, actor: Actor, person: Person, news: News, heard: Heard, text: str
    ) -> None:
        try:
            letter = self._commands.hint(person.id, text)
        except NotSteerableError, UnknownPersonError, OSError:
            self._unheard[person.id] = self._now()
        else:
            self._sent[actor.id] = _Sent(office, actor, news, heard, person.mailbox or "", letter)


@dataclass(frozen=True, slots=True)
class _Letter:
    id: str
    text: str


def _letter_from_before(person: Person) -> _Letter | None:
    """Ein Hinweis, der noch wartet und von dem dieses Programm nichts weiß."""
    heads = tuple(_head(speaking(language)) for language in Language)
    for each in person.letters:
        if each.quiet and each.delivered is None and each.text.startswith(heads):
            return _Letter(each.id, each.text)
    return None


def _head(say: Say) -> str:
    return say(sentence("guide.letter"))


def words(news: News, say: Say) -> str:
    """In der Sprache des Büros. Vom Nutzer, aber keine Nachricht von ihm."""
    return without_password("\n".join([_head(say), *_lines(news, say)]))


def _lines(news: News, say: Say) -> Iterator[str]:
    if news.pace:
        yield say(sentence(pace_in_words(news.pace), count=news.pace.at_once))
    groups: Sequence[tuple[str, Sequence[Guideline]]] = (
        ("guide.letter_over", news.over),
        ("guide.letter_changed", news.changed),
        ("guide.letter_new", news.fresh),
    )
    for key, rules in groups:
        if rules:
            yield say(sentence(key))
            yield from (f"- {each.text}" for each in rules)
    if news.later:
        yield say(sentence("guide.letter_later", count=news.later))
