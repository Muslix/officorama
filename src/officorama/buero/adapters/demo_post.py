"""Was der Nutzer in der Vorführung drückt und schreibt. Es gilt, bis das Programm endet.

Alle Zeiten sind Sekunden seit dem Start der Vorführung.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from threading import Lock

from officorama.steuerung.domain.enclosures import UnknownEnclosureError, name_of
from officorama.steuerung.domain.post import DeliveredError, Letter, UnknownLetterError

STEP = 4.0
"""So lange dauert der laufende Schritt noch: Dann steht, wer anhalten soll, und eine Nachricht
kommt an. Steht die Vorführung still, geht kein Schritt zu Ende."""


@dataclass(frozen=True, slots=True)
class Order:
    """Was der Nutzer zuletzt gedrückt hat: „Hold“ oder „Weiter“."""

    hold: bool
    at: float
    stands: float
    """Ab dann läuft nichts mehr."""


@dataclass(slots=True)
class _Written:
    id: str
    text: str
    at: float
    enclosures: int
    delivered: float | None = None
    withdrawn: bool = False
    quiet: bool = False


class DemoPost:
    """`since` ist überall, seit wann die Sitzung läuft: Was davor war, galt ihrer Vorgängerin."""

    def __init__(self, time: Callable[[float], datetime]) -> None:
        self._time = time
        self._orders: dict[str, Order] = {}
        self._written: dict[str, list[_Written]] = {}
        self._arrived: list[tuple[str, Letter]] = []
        self._answered: dict[tuple[str, str], float] = {}
        """Je Person und Rückfrage, wann der Nutzer sie im Büro beantwortet hat."""
        self._enclosures: list[str] = []
        """Nur die Namen: Was der Nutzer hier anhängt, sieht niemand an."""
        self._writing = Lock()

    def order(self, person: str, since: float) -> Order | None:
        order = self._orders.get(person)
        return order if order and order.at >= since else None

    def stands(self) -> tuple[float, ...]:
        """Ab wann nichts mehr läuft, bei jedem, bei dem der Nutzer zuletzt „Hold“ drückte."""
        return tuple(order.stands for order in tuple(self._orders.values()) if order.hold)

    def press(self, person: str, order: Order) -> None:
        self._orders[person] = order

    def answer(self, person: str, inquiry: str, now: float) -> None:
        self._answered[person, inquiry] = now

    def answered(self, person: str, inquiry: str) -> float | None:
        return self._answered.get((person, inquiry))

    def enclose(self, file: str, data: bytes, now: float) -> str:
        with self._writing:
            name = name_of(file, data, self._time(now), f"{len(self._enclosures):x}")
            self._enclosures.append(name)
            return name

    def write(
        self,
        person: str,
        text: str,
        enclosures: Sequence[str],
        now: float,
        quiet: bool = False,
    ) -> str:
        with self._writing:
            if not set(enclosures) <= set(self._enclosures):
                raise UnknownEnclosureError
            letters = self._written.setdefault(person, [])
            millisecond = int(self._time(now).timestamp() * 1000)
            letter = f"{len(letters) + 1:06d}-{millisecond}"
            letters.append(_Written(letter, text, now, len(set(enclosures)), quiet=quiet))
            return letter

    def is_delivered(self, person: str, letter: str) -> bool:
        with self._writing:
            written = self._written.get(person, ())
            return any(each.id == letter and each.delivered is not None for each in written)

    def withdraw(self, person: str, letter: str) -> None:
        with self._writing:
            for each in self._written.get(person, ()):
                if each.id == letter and not each.withdrawn:
                    if each.delivered is not None:
                        raise DeliveredError
                    each.withdrawn = True
                    return
        raise UnknownLetterError

    def letters(
        self, person: str, since: float, now: float, takes: float | None, working: bool = False
    ) -> tuple[Letter, ...]:
        """Stellt zu, was `takes` Sekunden gewartet hat; `None`, solange sie nichts annimmt. Ein
        Hinweis kommt nur an, während sie arbeitet, oder mit einer Nachricht."""
        with self._writing:
            letters = [
                each
                for each in self._written.get(person, ())
                if each.at >= since and not each.withdrawn
            ]
            due = [
                each
                for each in letters
                if each.delivered is None and takes is not None and now - each.at >= takes
            ]
            loud = [each for each in due if not each.quiet]
            for each in due if working or loud else ():
                each.delivered = now
            self._arrived += [(person, self._letter(each)) for each in loud]
            return tuple(map(self._letter, letters))

    def arrived(self) -> tuple[tuple[str, Letter], ...]:
        """Was seit dem letzten Mal zugestellt wurde, mit der Person, die es bekam."""
        with self._writing:
            arrived, self._arrived = tuple(self._arrived), []
            return arrived

    def _letter(self, written: _Written) -> Letter:
        delivered = None if written.delivered is None else self._time(written.delivered)
        return Letter(
            written.id,
            written.text,
            self._time(written.at),
            delivered,
            written.enclosures,
            written.quiet,
        )
