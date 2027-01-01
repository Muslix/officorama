"""Trägt an den Karten ein, ob ihr abgegebener Stand im Hauptbranch ist (docs/adr/0075).

Wer auf eine Karte wartet, rechnet mit dem, was dort steht: Das Board selbst fragt nie Git.
"""

import logging
from collections import Counter
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from officorama.board.application.board import Board
from officorama.board.domain.evidence import Around
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.refusals import BoardError
from officorama.buero.domain.readings import Condition, Office
from officorama.buero.domain.state import Readings
from officorama.buero.ports.branches import GitBook
from officorama.buero.ports.steps import FolderNotes
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.shared.language import in_words, speaking

logger = logging.getLogger(__name__)

RENEWED = timedelta(seconds=30)
"""So oft sagt es neu, was um eine arbeitende Sitzung ist: Ihr Werkzeug glaubt nur Frischem. Wer
nicht arbeitet, gibt nichts ab, und dann schreibt es nichts."""

AGAIN = timedelta(seconds=30)
"""So lange wartet es, bevor es ein Git noch einmal fragt, das eben nicht antwortete."""
SILENT = timedelta(minutes=2)
"""So lange darf Git schweigen, bevor „Fertig“ genügt. Bis dahin gilt, was es zuletzt sagte: Sonst
nähme jemand die nächste Karte, nur weil es einmal zu lange brauchte."""


@dataclass(slots=True)
class _Known:
    change: int
    handed: Mapping[int, HandedIn]
    """Welche Stände noch offen sind, solange sich am Board nichts tut."""
    sign: object = None
    """Bewegt sich nichts und kam nichts dazu, fragt es Git nicht noch einmal."""
    asked: datetime | None = None
    silent: dict[Tip, datetime] = field(default_factory=dict[Tip, datetime])
    """Seit wann Git zu einem Commit nichts sagt."""


class Arriving:
    """`look` ruft immer derselbe Thread."""

    def __init__(
        self,
        book: GitBook,
        board: Board,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
        notes: FolderNotes | None,
    ) -> None:
        self._book = book
        self._board = board
        self._readings = readings
        self._now = now
        self._notes = notes
        self._known: dict[str, _Known] = {}
        self._noted: dict[str, str] = {}
        """Welcher Ordner für jede Person dasteht."""
        self._told: dict[str, tuple[Around, datetime]] = {}
        """Was für jede daneben steht, und seit wann."""

    def look(self) -> bool:
        """`True`, wenn sich am Board etwas änderte."""
        readings = self._readings()
        self._note(readings)
        boards = readings.boards or {}
        here = [office for office in readings.offices if office.id in boards]
        self._known = {
            office.id: self._known[office.id] for office in here if office.id in self._known
        }
        changed = [self._follow(each, boards[each.id].change, readings) for each in here]
        return any(changed)

    def _follow(self, office: Office, change: int, readings: Readings) -> bool:
        try:
            known = self._known.get(office.id)
            if known is None:
                known = _Known(change, self._board.landing.handed_in(office.id))
            elif known.change != change:
                handed = self._board.landing.handed_in(office.id)
                known = replace(known, change=change, handed=handed)
            self._known[office.id] = known
            if not known.handed:
                known.sign = None  # Was danach abgegeben wird, ist neu, auch derselbe Commit.
                return False
            if not self._is_due(known, office, readings):
                return False
            news = self._news(known, self._asked(known, office))
            return bool(news) and self._board.landing.reach(office.id, news)
        except BoardError as error:
            self._known.pop(office.id, None)  # Die nächste Runde beginnt von vorn.
            logger.info("Was abgegeben ist, sagt das Board gerade nicht: %s", error.problem.key)
            return False

    def _is_due(self, known: _Known, office: Office, readings: Readings) -> bool:
        checkout = readings.checkouts.get(office.id)
        repository = checkout.repository if checkout else None
        now = self._now()
        sign = (
            repository and repository.sign,
            # Mit der Nummer: Zwei Karten können denselben Commit abgeben.
            frozenset((number, each.tip) for number, each in known.handed.items()),
        )
        # Dass sich nichts bewegt, sagt auch ein alter Stand, wenn Git seitdem nicht antwortet.
        stale = known.silent or repository is None or now - repository.asked > SILENT
        rested = known.asked is None or now - known.asked >= AGAIN
        if sign == known.sign and not (stale and rested):
            return False
        known.sign, known.asked = sign, now
        return True

    def _asked(self, known: _Known, office: Office) -> Mapping[Tip, Whereabouts]:
        tips = {each.tip for each in known.handed.values() if each.tip}
        try:
            return self._book.reached(office, tips)
        except RepositoryError as error:
            logger.info("Ob es im Hauptbranch ist, sagt Git gerade nicht: %s", error)
            return {}

    def _news(self, known: _Known, answers: Mapping[Tip, Whereabouts]) -> Mapping[int, HandedIn]:
        now, silent, news = self._now(), dict[Tip, datetime](), dict[int, HandedIn]()
        for number, handed in known.handed.items():
            tip = handed.tip
            if tip is None:  # pragma: no cover (nach dem fragt niemand)
                continue
            reached = answers.get(tip, Whereabouts(Reach.UNKNOWN))
            if reached.reach is Reach.UNKNOWN:
                silent[tip] = known.silent.get(tip, now)
                if now - silent[tip] < SILENT:
                    continue
            if reached != handed.reached:
                news[number] = replace(handed, reached=reached)
        known.silent = silent
        return news

    def _note(self, readings: Readings) -> None:
        """Wo jede Person gerade baut: Beim Abgeben sieht ihr Werkzeug dort nach."""
        if self._notes is None:
            return
        folders = {
            person.id: person.folder
            for person in readings.people
            if person.condition is not Condition.AWAY and person.folder
        }
        for person, folder in folders.items():
            if self._noted.get(person) != folder:
                with suppress(OSError):  # Die nächste Runde versucht es wieder.
                    self._notes.note(person, folder)
                    self._noted[person] = folder
        self._noted = {person: at for person, at in self._noted.items() if person in folders}
        self._note_around(self._notes, readings, folders)

    def _note_around(
        self, notes: FolderNotes, readings: Readings, folders: Mapping[str, str]
    ) -> None:
        """Was nur das Büro sieht: was im Hintergrund noch läuft und wer den Ordner teilt."""
        now = self._now()
        languages = {office.id: office.language for office in readings.offices}
        places = Counter(folder.casefold() for folder in folders.values())
        for person in readings.people:
            if person.id not in folders or person.office not in languages:
                continue
            say = speaking(languages[person.office])
            commands = tuple(in_words(each, say) for each in person.commands)
            around = Around(commands, shared=places[folders[person.id].casefold()] > 1)
            before, at = self._told.get(person.id, (None, now))
            old = person.condition is Condition.WORKING and now - at >= RENEWED
            if around != before or old:
                with suppress(OSError):  # Wie eben.
                    notes.note_around(person.id, around, now)
                    self._told[person.id] = around, now
        self._told = {person: each for person, each in self._told.items() if person in folders}
