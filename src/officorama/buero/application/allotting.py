"""Vergibt die Plätze für schwere Programme und weckt, wer dran ist (docs/adr/0092-plaetze.md)."""

from collections.abc import Callable, Mapping
from contextlib import suppress
from datetime import datetime, timedelta

from officorama.board.domain.card import Priority
from officorama.buero.application.commands import Commands
from officorama.buero.domain.heavy import Weight, heavier, proposed
from officorama.buero.domain.known_settings import LOAD_FULL, LOAD_LASTS, SLOTS
from officorama.buero.domain.offices import spoken_in
from officorama.buero.domain.readings import Condition, People, Person
from officorama.buero.domain.state import Readings, owners_of
from officorama.buero.domain.strain import Bounds
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.settings import SettingsMemory
from officorama.buero.ports.slots import Slots
from officorama.plaetze.application.asking import woken
from officorama.plaetze.domain.limits import limits_of, written
from officorama.plaetze.domain.line import Line, Scene, Someone
from officorama.shared.language import Sentence, sentence, speaking
from officorama.steuerung.domain.post import NotSteerableError

_AHEAD = {
    Priority.URGENT: timedelta(minutes=30),
    Priority.HIGH: timedelta(minutes=10),
    Priority.NORMAL: timedelta(),
    Priority.LOW: timedelta(minutes=-10),
}
"""So viel früher gilt eine Anfrage. Wer länger wartet als der Abstand, kommt vor jeder neuen dran,
auch vor einer dringenden."""


def slot_limits(memory: SettingsMemory) -> dict[str, int]:
    """Je Programm, wie viele der Nutzer zugleich will."""
    rows = memory.chosen(SLOTS)
    return limits_of(rows if isinstance(rows, tuple) else _usual())


def load_bounds(memory: SettingsMemory) -> Bounds:
    """Ab wann der PC als voll gilt."""
    full, lasts = (memory.chosen(each) or each.default for each in (LOAD_FULL, LOAD_LASTS))
    return Bounds(int(str(full)), timedelta(seconds=int(str(lasts))))


def _usual() -> tuple[str, ...]:
    return SLOTS.default if isinstance(SLOTS.default, tuple) else ()


class Allotting:
    """`tend` ruft immer derselbe Thread."""

    def __init__(
        self,
        slots: Slots,
        settings: SettingsMemory,
        commands: Commands,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._slots = slots
        self._settings = settings
        self._commands = commands
        self._readings = readings
        self._now = now
        self._weights: dict[str, Weight] = {}

    def lines(self) -> tuple[Line, ...]:
        return self._slots.lines()

    def tend(self) -> None:
        """Eine Runde. Wirft `LineError`."""
        readings = self._readings()
        self._weights = heavier(self._weights, readings.usage.rows)
        people = {person.id: person for person in readings.people}
        for request in self._slots.tend(_scene(readings, slot_limits(self._settings)), self._now()):
            say = speaking(spoken_in(readings.offices, people[request.person].office))
            # Geht es nicht, versucht es die nächste Runde, bis ihr Platz verfällt.
            with suppress(NotSteerableError, UnknownPersonError, OSError):
                self._commands.write(request.person, say(woken(request)))
                self._slots.told(request)

    def proposal(self) -> Sentence | None:
        """Was sich nach dem, was lief, zu begrenzen lohnt."""
        machine = self._readings().usage.machine
        rows = written(proposed(self._weights, slot_limits(self._settings), machine))
        return sentence("slots.proposal", rows=", ".join(rows)) if rows else None


def _scene(readings: Readings, limits: Mapping[str, int]) -> Scene:
    present = tuple(each for each in readings.people if each.condition is not Condition.AWAY)
    return Scene(
        runs=readings.usage.heavy,
        limits=limits,
        people={
            person.id: Someone(person.pause is not None, _AHEAD[_priority(person, readings)])
            for person in present
        },
        sessions={str(session): person for session, person in owners_of(present).items()},
        hold=_everyone_on_hold(present),
    )


def _everyone_on_hold(present: People) -> bool:
    """„Hold“ für alle merkt sich niemand: Es ist, wenn jeder steht, der stehen kann."""
    able = [person for person in present if person.steerable or person.pause]
    return bool(able) and all(person.pause for person in able)


def _priority(person: Person, readings: Readings) -> Priority:
    board = readings.at_board.get(person.office)
    cards = board.running if board else ()
    return next((card.priority for card in cards if card.person == person.id), Priority.NORMAL)
