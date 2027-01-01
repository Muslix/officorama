"""Wer in der Vorführung nach seiner Karte frisch weitermacht. Es gilt bis zum Ende ihres Tages.

Alle Zeiten sind Sekunden seit dem Start der Vorführung.
"""

from dataclasses import dataclass
from threading import Lock

from officorama.buero.adapters.demo_starts import FRESH_CONTEXT
from officorama.buero.domain.readings import Fresh
from officorama.steuerung.domain.clearing import Cleared, Outcome

LASTS = 0.8
"""So lange dauert es, bis der Kontext leer ist: Eine Minute ist hier eine Sekunde, und so lange
wartet das Büro darauf. Steht die Vorführung still, wird er es nie."""


@dataclass(slots=True)
class _Emptying:
    order: str
    at: float
    words: str | None
    dropped: float | None = None
    """So viel stand in ihrem Kontext, als er leer wurde."""


@dataclass(frozen=True, slots=True)
class Emptied:
    """Was daraus bis jetzt wurde."""

    sessions: tuple[str, ...]
    cleared: Cleared | None
    dropped: float | None
    """Zieh das von ihrem Kontext ab, dann bleibt der einer neuen Sitzung."""
    wakes: str | None = None
    """Diese Nachricht bekommt sie jetzt. Die gibt es nur einmal."""


class DemoFresh:
    def __init__(self) -> None:
        self._notes: dict[tuple[int, str], Fresh] = {}
        """Je Tag und Person. Am nächsten Tag beginnt alles von vorn."""
        self._emptying: dict[str, list[_Emptying]] = {}
        self._lock = Lock()

    def note(self, day: int, person: str) -> Fresh | None:
        return self._notes.get((day, person))

    def remember(self, day: int, person: str, fresh: Fresh | None) -> None:
        others = {known: each for known, each in self._notes.items() if known != (day, person)}
        self._notes = others | ({(day, person): fresh} if fresh else {})

    def empty(self, person: str, words: str | None, now: float) -> str:
        with self._lock:
            mine = self._emptying.setdefault(person, [])
            mine.append(_Emptying(f"{len(mine) + 1:06d}", now, words))
            return mine[-1].order

    def look(self, person: str, context: float, since: float, now: float) -> Emptied:
        """`since`: seit wann sie da ist. Was davor war, galt ihrer Vorgängerin."""
        with self._lock:
            done = [
                each
                for each in self._emptying.get(person, ())
                if each.at >= since and each.at + LASTS <= now
            ]
            sessions = (person, *(f"{person}-{each.order}" for each in done))
            if not done:
                return Emptied(sessions, None, None)
            last, wakes = done[-1], None
            if last.dropped is None:
                last.dropped, wakes = context - FRESH_CONTEXT, last.words
            return Emptied(sessions, Cleared(last.order, Outcome.DONE), last.dropped, wakes)
