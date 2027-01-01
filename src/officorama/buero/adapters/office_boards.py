"""Die Quelle „Board“: wie viele Karten und Fragen in jedem Büro wo liegen und was eben fertig
wurde."""

from collections.abc import Callable, Iterator, Mapping
from datetime import datetime

from officorama.board.application.counting import Counting
from officorama.board.domain.former import is_filed
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.tally import Tally
from officorama.buero.domain.events import MeetingBegins, TaskDone
from officorama.buero.domain.readings import Boards, HandedOver, handed_in
from officorama.buero.ports.sources import Reading, SourceError


class OfficeBoards:
    name = "Board"
    interval = 2.0

    def __init__(self, counting: Counting, now: Callable[[], datetime]) -> None:
        self._counting = counting
        self._now = now
        self._last: Mapping[str, Tally] | None = None

    def latest(self) -> Boards:
        """Wie bei der letzten Lesung, aus jedem Thread."""
        return self._last or {}

    def handed(self) -> HandedOver | None:
        """`None`, solange nie eine Lesung gelang. Aus jedem Thread."""
        return None if self._last is None else handed_in(self._last)

    def read(self) -> Reading[Boards]:
        try:
            tallies = self._counting.tallies()
        except BoardError as error:
            raise SourceError(error.problem) from error
        # Was beim ersten Blick schon fertig ist, wurde nicht eben fertig.
        before = tallies if self._last is None else self._last
        self._last = tallies
        events = (*self._finished(before, tallies), *self._met(before, tallies))
        return Reading(tallies, events)

    def _met(
        self, before: Mapping[str, Tally], tallies: Mapping[str, Tally]
    ) -> Iterator[MeetingBegins]:
        """Eben gehalten: Dann spielt die Seite es vor."""
        for office, tally in tallies.items():
            last = before[office].held_meeting if office in before else None
            now = tally.held_meeting
            if not now or is_filed(now) or office not in before:
                continue  # Eines aus einer Datei von früher war lange vorbei.
            if last is None or now.begun > last.begun:
                yield MeetingBegins(office, self._now())

    def _finished(
        self, before: Mapping[str, Tally], tallies: Mapping[str, Tally]
    ) -> Iterator[TaskDone]:
        for office, tally in tallies.items():
            if office not in before or before[office].known.before != tally.known.before:
                continue  # Eben aus der Datei übernommen: Fertig wurde das alles schon früher.
            known = {card.number for card in before[office].done}
            for card in tally.done:
                if card.number not in known:
                    yield TaskDone(office, self._now(), card.person, card.title)
