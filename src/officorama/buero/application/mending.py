"""Der Knopf an einem Fund: richtet, was am Board nicht zusammenpasst (ADR 0090)."""

from collections.abc import Callable
from contextlib import suppress
from datetime import datetime

from officorama.board.application.board import Arrangement, Board
from officorama.board.domain.actors import USER
from officorama.board.domain.refusals import RefusedError
from officorama.buero.application.commands import Commands
from officorama.buero.application.patrolling import Patrolling
from officorama.buero.application.rehoming import Rehoming
from officorama.buero.domain.findings import WITH_LETTER, Finding, Kind, Part
from officorama.buero.domain.offices import spoken_in
from officorama.buero.domain.orphans import NotOrphanedError
from officorama.buero.domain.state import Readings, without_doubtful
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import speaking
from officorama.steuerung.domain.post import NotSteerableError


class Mending:
    """Aus jedem Thread. Jede Karte für sich: Bricht es mittendrin ab, steht der Rest weiter da. Was
    sich seit dem letzten Blick geändert hat, bleibt, wie es ist."""

    def __init__(
        self,
        board: Board,
        rehoming: Rehoming,
        commands: Commands,
        patrolling: Patrolling,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._board = board
        self._rehoming = rehoming
        self._commands = commands
        self._patrolling = patrolling
        self._readings = readings
        self._now = now

    def fix(self, notice: str) -> None:
        """Wirft `UnknownAlertError`, wenn es den Fund nicht mehr gibt, `NotSteerableError`, wenn
        niemand die Nachricht bekommt, `BoardError` und `OSError`."""
        readings, now = without_doubtful(self._readings()), self._now()
        found = next(
            (
                each
                for office in readings.offices
                for each in readings.findings(office, now)
                if each.id == notice
            ),
            None,
        )
        if found is None:
            raise UnknownAlertError
        if found.kind in WITH_LETTER:
            self._ask(found, readings)
            return
        for part in found.parts:
            with suppress(RefusedError, NotOrphanedError):
                self._change(found, part)

    def _change(self, found: Finding, part: Part) -> None:
        match found.kind:
            case Kind.MERGED:
                self._board.finish(found.office, part.number, USER)
            case Kind.GONE if part.to:
                self._rehoming.give(found.office, part.number, part.to)
            case Kind.GONE:
                self._board.give_back(found.office, part.number, USER)
            case _:
                needs = self._board.card(found.office, part.number).card.texts.needs
                left = tuple(each for each in needs if each not in part.needs)
                self._board.arrange(found.office, part.number, Arrangement(needs=left), USER)

    def _ask(self, found: Finding, readings: Readings) -> None:
        """Erst gemerkt, dann geschrieben: Ein zweiter Klick schreibt nicht noch einmal."""
        say = speaking(spoken_in(readings.offices, found.office))
        written = False
        for part in found.parts:
            if not part.to or not part.words or not self._patrolling.asks(part.key):
                continue
            try:
                self._commands.write(part.to, say(part.words))
                written = True
            except NotSteerableError, UnknownPersonError, OSError:
                self._patrolling.asks_not(part.key)
        if not written:
            raise NotSteerableError
