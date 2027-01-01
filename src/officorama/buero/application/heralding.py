"""Sagt den Betroffenen, was im Hauptbranch neu ist (docs/spec.md, Abschnitt 8, und
docs/adr/0066). Geweckt wird dafür niemand, und wer nicht betroffen ist, hört nichts."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.buero.application.commands import Commands
from officorama.buero.application.trailing import Trailing
from officorama.buero.domain.catching_up import branch_of
from officorama.buero.domain.main_news import concerning, is_main_news, words_for
from officorama.buero.domain.overlaps import SHARED_FILES
from officorama.buero.domain.readings import Office, Person
from officorama.buero.domain.state import Readings
from officorama.buero.ports.branches import GitBook
from officorama.buero.ports.roles import UnknownPersonError
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.drift import Drift
from officorama.steuerung.domain.post import (
    DeliveredError,
    NotSteerableError,
    UnknownLetterError,
)

logger = logging.getLogger(__name__)

GATHERING = timedelta(minutes=1)
"""So lange wartet es nach dem ersten neuen Commit, ob noch welche kommen: Dann ist es ein
Hinweis."""
TRIES = 3
"""So oft versucht es das Büro bei jemandem, dem es gerade nicht schreiben kann."""


@dataclass(frozen=True, slots=True)
class _Sent:
    mailbox: str
    letter: str
    since: str | None
    """Ab diesem Commit erzählt er; `None`: Das weiß niemand mehr. Wird er
    überholt, beginnt der nächste dort."""


@dataclass(slots=True)
class _Heard:
    """Was jemand vom Hauptbranch weiß."""

    until: str | None
    """Bis zu diesem Commit ist sie im Bild; `None`: Das weiß niemand mehr."""
    failed: int = 0


class Heralding:
    """`tend` ruft immer derselbe Thread."""

    def __init__(
        self,
        book: GitBook,
        trailing: Trailing,
        commands: Commands,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._book = book
        self._trailing = trailing
        self._commands = commands
        self._readings = readings
        self._now = now
        self._heard: dict[str, _Heard] = {}
        self._sent: dict[str, _Sent] = {}
        """Je Person ihr letzter Hinweis."""
        self._moved: dict[str, datetime] = {}
        """Je Büro, seit wann es etwas zu sagen gibt."""

    def tend(self) -> None:
        readings = self._readings()
        for office in readings.offices:
            checkout, drift = readings.checkouts.get(office.id), self._trailing.drift(office.id)
            if checkout is None or drift is None:
                continue
            here = [
                (person, branch)
                for person in readings.people
                if person.office == office.id and person.mailbox and not person.mute
                for branch in (branch_of(person, checkout),)
                if branch
            ]
            self._tend(office, drift, here)

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog eine Nachricht zurück. War es ein Hinweis, kommt er nicht wieder."""
        sent = self._sent.get(person)
        if sent and sent.letter == letter:
            self._sent.pop(person, None)

    def _tend(self, office: Office, drift: Drift, here: list[tuple[Person, str]]) -> None:
        newest = drift.main.commit
        for person, _ in here:
            if person.id not in self._heard or not office.catching.hints:
                self._begin(person, newest)
        behind = [each for each in here if self._heard[each[0].id].until != newest]
        if not behind:
            self._moved.pop(office.id, None)
        elif self._now() - self._moved.setdefault(office.id, self._now()) >= GATHERING:
            del self._moved[office.id]  # Was nicht klappt, kommt in einer Minute wieder dran.
            for person, branch in behind:
                self._tell(office, drift, person, branch)

    def _begin(self, person: Person, newest: str) -> None:
        """Ab hier hört sie, was neu ist. Was schon da war, steht in ihrer nächsten Karte. Liegt von
        vor einem Neustart noch ein Hinweis ungelesen da, wird er beim nächsten Mal ersetzt."""
        left = next(
            (
                letter.id
                for letter in person.letters
                if letter.quiet and not letter.delivered and is_main_news(letter.text)
            ),
            None,
        )
        if left and person.mailbox and person.id not in self._heard:
            self._sent[person.id] = _Sent(person.mailbox, left, None)
        self._heard[person.id] = _Heard(newest)

    def _tell(self, office: Office, drift: Drift, person: Person, branch: str) -> None:
        heard, newest = self._heard[person.id], drift.main.commit
        try:
            self._take_back(person.id, heard)
            news = self._book.arrivals(office, branch, heard.until, newest)
            rules = SHARED_FILES if office.shared_files is None else office.shared_files
            if told := concerning(news, rules):
                words = words_for(told, drift.main.name, branch, office.language)
                letter = self._commands.hint(person.id, words)
                self._sent[person.id] = _Sent(person.mailbox or "", letter, heard.until)
        except (RepositoryError, NotSteerableError, UnknownPersonError, OSError) as error:
            heard.failed += 1
            logger.info("Der Hinweis auf den Hauptbranch ging nicht hinaus: %s", error)
            if heard.failed < TRIES:
                return
        self._heard[person.id] = _Heard(newest)

    def _take_back(self, person: str, heard: _Heard) -> None:
        """Hat sie den letzten noch nicht gelesen, steht im neuen beides."""
        sent = self._sent.pop(person, None)
        if sent is None:
            return
        try:
            self._commands.retract(sent.mailbox, sent.letter)
        except DeliveredError:
            return
        except UnknownLetterError, NotSteerableError:
            pass  # Den Briefkasten gibt es nicht mehr, gelesen hat sie ihn also nicht.
        except OSError:
            self._sent[person] = sent
            raise
        heard.until = sent.since
