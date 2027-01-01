"""Stupst an, wer hängt, und weckt jemanden, wenn alle aufeinander warten (docs/spec.md, Abschnitt
11, und docs/adr/0090-wachrunde.md)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.domain.actors import THE_OFFICE
from officorama.board.domain.history import Entry
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.tally import CardInBrief
from officorama.buero.application.commands import Commands
from officorama.buero.domain.findings import ASKED, FINDING
from officorama.buero.domain.orphans import present
from officorama.buero.domain.patrol import (
    STANDSTILL,
    Nudge,
    Patrol,
    Stand,
    Standstill,
    stand_of,
    stand_of_standstill,
    standstill_nudge,
    went_on,
)
from officorama.buero.domain.readings import Condition, Office
from officorama.buero.domain.state import Readings, notices_of, without_doubtful
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.buero.ports.patrol import PatrolMemory
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Sentence, in_words, sentence, speaking, together
from officorama.steuerung.domain.post import NotSteerableError

TRY_AGAIN = timedelta(minutes=1)
"""So lange versucht es das Büro bei einem Vorfall nicht noch einmal, wenn sich eben nicht schreiben
ließ."""
REMEMBERED = timedelta(days=30)
"""So lange merkt es sich einen Vorfall mindestens."""


class Patrolling:
    """`tend` ruft immer derselbe Thread. Was schon hinausging, steht immer zuerst in der Datei:
    Endet das Programm dazwischen, geht lieber keine Nachricht hinaus als zwei."""

    def __init__(
        self,
        memory: PatrolMemory,
        board: Board,
        commands: Commands,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._memory = memory
        self._board = board
        self._commands = commands
        self._readings = readings
        self._now = now
        self._lock = Lock()
        self._known: Patrol | None = None
        """`None`, solange nicht gelesen."""
        self._unheard: dict[str, datetime] = {}
        """Zu welchen Vorfällen sich eben nicht schreiben ließ und wann."""
        self._busy: dict[str, datetime] = {}
        """Je Stillstand, seit wann der Angestupste wieder am Stück arbeitet."""
        self._opened: dict[str, datetime] = {}
        """Je Büro, in dem jemand ist, seit wann."""

    def shown(self) -> Patrol | None:
        """Was schon versucht ist; `None`, solange das niemand weiß. Dann steht jede Warnung da."""
        known = self._known
        return known and replace(known, unheard=frozenset(self._unheard), opened=self._opened)

    def tend(self) -> bool:
        """Eine Runde. Am Board ändert sie nie etwas. Wirft `OSError`, wenn sich nicht lesen oder
        merken lässt, wer schon eine Nachricht bekam: Dann geht keine hinaus."""
        readings, now = without_doubtful(self._readings()), self._now()
        with self._lock:
            self._load()
            self._unheard = {key: at for key, at in self._unheard.items() if now - at < TRY_AGAIN}
            there = {each.office for each in readings.people if present((each,))}
            self._opened = {office: self._opened.get(office, now) for office in there}
            for office in readings.offices:
                if office.nudges:
                    self._after_standstill(office, readings, now)
                    self._wake(office, readings, now)
            self._nudge(readings, now)
        return False

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog die Nachricht zurück. Eine zweite geht nicht hinaus."""
        with self._lock:
            known = self._load()
            for key, each in known.nudges.items():
                if (each.person, each.letter) == (person, letter):
                    self._save(_with(known, key, replace(each, letter="")))
                    return

    def let_go(self, notice: str) -> bool:
        """Der Nutzer findet das so in Ordnung. `False`, wenn `notice` etwas anderes meint. Wirft
        `UnknownAlertError`, wenn es nicht mehr gilt, und `OSError`."""
        if not notice.startswith((f"{STANDSTILL}:", f"{FINDING}:")):
            return False
        readings, now = without_doubtful(self._readings()), self._now()
        meant = {
            key for each in notices_of(readings, now) if each.id == notice for key in each.keys
        }
        with self._lock:
            known = self._load()
            if not meant:
                raise UnknownAlertError
            self._save(replace(known, fine={**known.fine, **dict.fromkeys(meant, now)}))
        return True

    def _load(self) -> Patrol:
        if self._known is None:
            self._known = self._memory.load()
        return self._known

    def _save(self, patrol: Patrol) -> None:
        self._memory.save(patrol)
        self._known = patrol

    def asks(self, key: str) -> bool:
        """Gleich bekommt jemand auf Knopfdruck eine Nachricht dazu. `False`, wenn das eben schon
        geschah."""
        now = self._now()
        with self._lock:
            known = self._load()
            if key in known.asked and now - known.asked[key] < ASKED:
                return False
            self._save(replace(known, asked={**known.asked, key: now}))
        return True

    def asks_not(self, key: str) -> None:
        """Sie ging doch nicht hinaus."""
        with self._lock:
            known = self._load()
            asked = {each: at for each, at in known.asked.items() if each != key}
            self._save(replace(known, asked=asked))

    def _after_standstill(self, office: Office, readings: Readings, now: datetime) -> None:
        """Arbeitet seit dem letzten Stillstand wieder jemand, ist der vorbei."""
        known = self._load()
        standing, board = standstill_nudge(office.id, known), readings.at_board.get(office.id)
        if standing is None or board is None:
            return
        key, nudge = standing
        nudged = next((each for each in readings.people if each.id == nudge.person), None)
        if nudged and nudged.condition is Condition.WORKING:
            self._busy.setdefault(key, now)
        else:
            self._busy.pop(key, None)
        if went_on(nudge, board, readings.people, self._busy.get(key), now):
            self._busy.pop(key, None)
            self._save(_with(known, key, replace(nudge, over=True)))

    def _wake(self, office: Office, readings: Readings, now: datetime) -> None:
        found = readings.standstill(office)
        if found is None:
            return
        stand = stand_of_standstill(found, office, self._seen(), readings.limits, now)
        if stand is Stand.DUE:
            held = tuple(each.number for each in readings.at_board[office.id].held)
            nudge = Nudge(office.id, found.person.id, now, cards=held)
            self._send(found.id, nudge, self._about_standstill(office, found, now), office, now)

    def _nudge(self, readings: Readings, now: datetime) -> None:
        offices = {each.id: each for each in readings.offices}
        people = {each.id: each for each in readings.people}
        for alert in readings.alerts:
            office = offices.get(alert.office or "")
            person = people.get(alert.person or "")
            if office is None or person is None or alert.suggestion is None:
                continue
            stand = stand_of(alert, office, person, self._seen(), readings.limits, now)
            if stand is Stand.DUE:
                nudge = Nudge(office.id, person.id, now)
                self._send(alert.id, nudge, alert.suggestion, office, now)

    def _seen(self) -> Patrol:
        return replace(self._load(), unheard=frozenset(self._unheard))

    def _send(
        self, key: str, nudge: Nudge, words: str | Sentence, office: Office, now: datetime
    ) -> None:
        before = _recent(self._load(), now)
        self._memory.save(_with(before, key, nudge))
        try:
            letter = self._commands.write(nudge.person, in_words(words, speaking(office.language)))
        except NotSteerableError, UnknownPersonError, OSError:
            self._unheard[key] = now
            self._save(before)
            return
        # Hier gilt es sofort. Ohne die Kennung in der Datei bleibt es auch danach bei dieser einen.
        self._known = _with(before, key, replace(nudge, letter=letter))
        self._memory.save(self._known)

    def _about_standstill(self, office: Office, found: Standstill, now: datetime) -> Sentence:
        since = f"{found.since.astimezone(now.tzinfo):%H:%M}"
        cards = together((self._card(office.id, each, now) for each in found.cards), "patrol.list")
        key = "patrol.wake_one" if len(found.cards) == 1 else "patrol.wake_lead"
        return sentence(key, time=since, cards=cards or "")

    def _card(self, office: str, card: CardInBrief, now: datetime) -> Sentence:
        """Mit dem, der dort zuletzt etwas schrieb: Oft steht die Antwort schon da."""
        number, last = str(card.number), self._last_word(office, card.number)
        if last is None:
            return sentence("patrol.card", number=number, title=card.title)
        who = sentence("cards.the_user") if last.who.is_user else last.who.name
        at = last.at.astimezone(now.tzinfo)
        when = f"{at:%H:%M}"
        if at.date() != now.date():
            when = f"{at:%d.%m. %H:%M}"  # kein Text: So stehen Tage in beiden Sprachen.
        return sentence("patrol.card_last", number=number, title=card.title, who=who, time=when)

    def _last_word(self, office: str, number: int) -> Entry | None:
        try:
            entries = self._board.card(office, number).entries
        except BoardError:
            return None  # Auch ohne das weiß sie, worum es geht.
        said = (each for each in reversed(entries) if each.who.id != THE_OFFICE.id)
        return next(said, None)


def _with(patrol: Patrol, key: str, nudge: Nudge) -> Patrol:
    return replace(patrol, nudges={**patrol.nudges, key: nudge})


def _recent(patrol: Patrol, now: datetime) -> Patrol:
    """Ohne das, woran sich niemand mehr erinnern muss."""
    return replace(
        patrol,
        nudges={key: each for key, each in patrol.nudges.items() if now - each.at < REMEMBERED},
        fine={key: at for key, at in patrol.fine.items() if now - at < REMEMBERED},
        asked={key: at for key, at in patrol.asked.items() if now - at < ASKED},
    )
