"""Die Wachrunde: wen das Büro von selbst anstupst, und ab wann es der Nutzer erfährt
(docs/adr/0090-wachrunde.md).

Alles rechnet sich aus dem Stand aus. Gemerkt ist nur, was schon hinausging: So bekommt niemand
wegen desselben Vorfalls eine zweite Nachricht, auch nicht nach einem Neustart.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum, auto

from officorama.board.domain.tally import CardInBrief, Tally
from officorama.buero.domain.alarms import limit_holds, used_up
from officorama.buero.domain.dispatching import stands_still
from officorama.buero.domain.helpers import Helpers
from officorama.buero.domain.orphans import present
from officorama.buero.domain.readings import Alert, Condition, Limits, Office, Person
from officorama.buero.domain.responsible import lead_of

PATIENCE = timedelta(minutes=10)
"""So lange hat jemand nach dem Anstupsen, bevor es unter „Für dich“ steht."""
STILL = timedelta(minutes=1)
"""So lange arbeitet niemand, bevor es ein Stillstand ist und keine Pause zwischen zwei
Nachrichten."""
AT_IT = timedelta(minutes=2)
"""Ab so viel Arbeit am Stück kam der Angestupste wieder in Gang. Eine kurze Antwort allein ist noch
keine: Sonst weckte ihn das Büro danach gleich wieder, immer im Kreis."""
STANDSTILL = "stillstand"
"""So beginnt die Kennung, wenn alle aufeinander warten."""


@dataclass(frozen=True, slots=True)
class Nudge:
    """Eine Nachricht, die das Büro von selbst schrieb."""

    office: str
    person: str
    at: datetime
    letter: str = ""
    """Ihre Kennung. Leer, wenn der Nutzer sie zurückzog oder das Programm endete, bevor sie
    hinausging: Dann steht der Vorfall gleich unter „Für dich“, eine zweite gibt es nicht."""
    cards: tuple[int, ...] = ()
    """Beim Stillstand: was damals in Arbeit war."""
    over: bool = False
    """Seit diesem Stillstand hat wieder jemand gearbeitet. Der nächste ist ein neuer."""


@dataclass(frozen=True, slots=True)
class Patrol:
    nudges: Mapping[str, Nudge] = field(default_factory=dict[str, Nudge])
    """Je Vorfall."""
    fine: Mapping[str, datetime] = field(default_factory=dict[str, datetime])
    """Was der Nutzer so in Ordnung findet und seit wann."""
    asked: Mapping[str, datetime] = field(default_factory=dict[str, datetime])
    """Zu welchen Funden jemand auf seinen Knopfdruck eine Nachricht bekam und wann."""
    unheard: Collection[str] = frozenset()
    """Vorfälle, zu denen sich eben nicht schreiben ließ."""
    opened: Mapping[str, datetime] = field(default_factory=dict[str, datetime])
    """Je Büro, in dem jemand ist, seit wann die Wachrunde das sieht. Nicht gespeichert."""


class Stand(Enum):
    """Was das Büro mit einem Vorfall tut."""

    OPEN = auto()
    """Der Nutzer muss es wissen, anstupsen kann das Büro hier nicht."""
    DUE = auto()
    """Jetzt geht die Nachricht hinaus."""
    QUIET = auto()
    """Abwarten, dazu ist noch nichts zu sagen."""
    TRIED = auto()
    """Angestupst, und es hat nichts geändert."""


@dataclass(frozen=True, slots=True)
class Standstill:
    """Karten sind in Arbeit, und niemand arbeitet."""

    office: str
    cards: tuple[CardInBrief, ...]
    since: datetime
    person: Person
    """Wem das Büro schreibt: wer die eine Karte hat, bei mehreren die Leitung."""

    @property
    def id(self) -> str:
        return f"{STANDSTILL}:{self.office}:{self.since.astimezone(UTC):%Y%m%dT%H%M%S}"


def after_hours(office: Office) -> bool:
    """Feierabend: Wer jetzt nichts tut, soll das auch."""
    return office.evening is not None or office.dispatch.resting is not None


def is_reachable(person: Person) -> bool:
    return person.mailbox is not None and not person.mute


def may_hear(person: Person) -> bool:
    """Ob das Büro ihr von selbst schreiben darf: nie, solange sie auf den Nutzer wartet oder
    angehalten ist."""
    return (
        person.condition in (Condition.WORKING, Condition.FREE)
        and person.pause is None
        and not person.needs_approval
        and person.relief is None
        and is_reachable(person)
        and not stands_still(person)
        and not (person.terminal and person.terminal.is_lost)
    )


def about(alert: Alert, patrol: Patrol) -> Nudge | None:
    """Womit das Büro wegen dieser Warnung schon schrieb. Reißt jemand kurz nach dem Anstupsen noch
    einmal ab, ist es derselbe Vorfall."""
    if known := patrol.nudges.get(alert.id):
        return known
    return next(
        (
            each
            for key, each in patrol.nudges.items()
            if each.person == alert.person
            and not _is_standstill(key)
            and each.at <= alert.since < each.at + PATIENCE
        ),
        None,
    )


def stand_of(
    alert: Alert,
    office: Office,
    person: Person | None,
    patrol: Patrol,
    limits: Limits | None,
    now: datetime,
) -> Stand:
    """`limits` so, wie sie zuletzt gemessen wurden."""
    if not (office.nudges and alert.can_nudge and person):
        return Stand.OPEN
    if known := about(alert, patrol):
        return _after(known, now)
    broken = person.signals.broken if person.signals else None
    if (
        alert.id in patrol.unheard
        or after_hours(office)
        or not may_hear(person)
        or used_up(limits, now)
        or (broken and limit_holds(broken, limits, now))
    ):
        return Stand.OPEN
    return Stand.QUIET if _just_nudged(person, patrol, now) else Stand.DUE


def standstill_in(
    office: Office, board: Tally, people: Iterable[Person], helpers: Helpers
) -> Standstill | None:
    """Niemand arbeitet, und mindestens eine Karte ist bei jemandem in Arbeit, der weitermachen
    könnte. Wie lange schon, sagt `since`.

    Ein laufender Befehl, eine lange Denkpause und ein Helfer stehen im Zustand schon als Arbeit.
    """
    everyone = [each for each in people if each.office == office.id]
    there = present(everyone)
    here = [each for each in everyone if each.id in there and not each.relieved]
    if any(each.condition in (Condition.WORKING, Condition.UNKNOWN) for each in here):
        return None
    if board.running_meeting or board.dispatch.out:
        return None  # Da ist gerade etwas unterwegs.
    sessions = {session for each in here for session in each.all_sessions}
    helping = [
        each for each in helpers.helpers if each.office == office.id or each.session in sessions
    ]
    if any(each.ended is None for each in helping):
        return None
    idle = {each.id: each for each in here if _could_go_on(each)}
    holders = {
        held.number: idle[held.by.id]
        for held in board.held
        if held.by.id in idle
        and not any(each.holds(held.number, held.by.id) for each in board.asked)
    }
    cards = tuple(card for card in board.running if card.number in holders)
    if not cards:
        return None
    letters = [letter for each in here for letter in each.letters if not letter.quiet]
    since = max(
        [
            *(each.since for each in here),
            *(each.ended for each in helping if each.ended),
            *(letter.delivered or letter.written for letter in letters),
        ]
    )
    holder = holders[cards[0].number]
    lead = lead_of(office.id, here) if len(cards) > 1 else None
    person = lead if lead and is_reachable(lead) else holder
    return Standstill(office.id, cards, since, person)


def _could_go_on(person: Person) -> bool:
    """Sie ist frei und wartet auf niemanden. Wer abriss, hat dafür schon eine eigene Warnung."""
    broken = person.signals.broken if person.signals else None
    return (
        person.condition is Condition.FREE
        and person.pause is None
        and person.relief is None
        and broken is None
    )


def standstill_nudge(office: str, patrol: Patrol) -> tuple[str, Nudge] | None:
    """Der Stillstand, wegen dem das Büro dort zuletzt schrieb, solange er andauert."""
    return next(
        (
            (key, each)
            for key, each in patrol.nudges.items()
            if each.office == office and _is_standstill(key) and not each.over
        ),
        None,
    )


def stand_of_standstill(
    found: Standstill, office: Office, patrol: Patrol, limits: Limits | None, now: datetime
) -> Stand:
    if (
        not office.nudges
        or after_hours(office)
        or now - found.since < STILL
        or used_up(limits, now)
        or found.id in patrol.fine
    ):
        return Stand.QUIET
    if known := standstill_nudge(office.id, patrol):
        return Stand.QUIET if known[0] in patrol.fine else _after(known[1], now)
    if found.id in patrol.unheard or not is_reachable(found.person):
        return Stand.OPEN
    if not may_hear(found.person):
        return Stand.QUIET  # Dass sie wartet oder angehalten ist, weiß der Nutzer schon.
    return Stand.QUIET if _just_nudged(found.person, patrol, now) else Stand.DUE


def went_on(
    nudge: Nudge, board: Tally, people: Iterable[Person], busy_since: datetime | None, now: datetime
) -> bool:
    """Ob seit diesem Anstupsen wieder gearbeitet wurde. `busy_since`: seit wann der Angestupste am
    Stück arbeitet."""
    if busy_since is not None and now - busy_since >= AT_IT:
        return True
    if {held.number for held in board.held} != set(nudge.cards):
        return True
    return any(
        each.office == nudge.office
        and each.id != nudge.person
        and each.condition is not Condition.AWAY
        and each.since > nudge.at
        for each in people
    )


def _after(nudge: Nudge, now: datetime) -> Stand:
    if not nudge.letter:
        return Stand.OPEN
    return Stand.TRIED if now - nudge.at >= PATIENCE else Stand.QUIET


def _just_nudged(person: Person, patrol: Patrol, now: datetime) -> bool:
    """Zwei Vorfälle zugleich sind noch kein Grund für zwei Nachrichten hintereinander."""
    return any(
        each.person == person.id and each.letter and now - each.at < PATIENCE
        for each in patrol.nudges.values()
    )


def _is_standstill(key: str) -> bool:
    return key.startswith(f"{STANDSTILL}:")
