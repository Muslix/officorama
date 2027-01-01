"""Eine verwaiste Karte jemandem geben, der da ist, auf Knopfdruck (docs/spec.md, Abschnitt 8)."""

from collections.abc import Callable
from contextlib import suppress

from officorama.board.application.board import Board
from officorama.buero.application.commands import Commands
from officorama.buero.domain.offices import UnknownOfficeError, spoken_in
from officorama.buero.domain.orphans import NotOrphanedError
from officorama.buero.domain.state import Readings
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import sentence, speaking
from officorama.steuerung.domain.post import NotSteerableError


class Rehoming:
    """Aus jedem Thread. Der Stand sagt, wer da ist, das Board, wer die Karte noch hat."""

    def __init__(self, board: Board, commands: Commands, readings: Callable[[], Readings]) -> None:
        self._board = board
        self._commands = commands
        self._readings = readings

    def give(self, office: str, number: int, person: str) -> None:
        """Wirft `UnknownOfficeError`, `NotOrphanedError` oder `BoardError`; dann bleibt die Karte,
        wo sie ist."""
        readings = self._readings()
        if all(each.id != office for each in readings.offices):
            raise UnknownOfficeError
        orphan = next((each for each in readings.orphans(office) if each.number == number), None)
        heir = next((each for each in orphan.heirs if each.id == person), None) if orphan else None
        if orphan is None or heir is None:
            raise NotOrphanedError
        # Nahm sie inzwischen jemand anderes, geht hier nichts mit.
        if not self._board.pass_on(office, orphan.by.id, heir, (number,)):
            raise NotOrphanedError
        title = self._board.card(office, number).card.texts.title
        words = sentence("orphan.yours", number=str(number), title=title)
        # Die Karte ist ihre, auch wenn sie es erst am Board liest.
        with suppress(NotSteerableError, UnknownPersonError, OSError):
            self._commands.write(person, speaking(spoken_in(readings.offices, office))(words))
