"""Wer startet, macht von selbst dort weiter, wo seine Rolle aufhörte (docs/adr/0070)."""

from collections.abc import Callable, Iterable, Mapping

from officorama.board.application.board import Board
from officorama.board.domain.handing_over import Left, left_by
from officorama.board.domain.refusals import BoardError
from officorama.buero.domain.orphans import present
from officorama.buero.domain.readings import Office, People
from officorama.buero.domain.roles import GUESTS
from officorama.shared.roles import is_examiner


class Continuing:
    """Aus jedem Thread. Liest das Board erst, wenn jemand fragt."""

    def __init__(self, board: Board | None, people: Callable[[], People]) -> None:
        self._board = board
        self._people = people

    def left(self, office: Office, roles: Iterable[str]) -> Mapping[str, Left]:
        """Je Rolle, was sie von den Sitzungen davor übernimmt. Es fehlt, für wen nichts daliegt,
        der Prüfer, der nur zum Rückblick misst (ADR 0064), und jeder in einem Büro, in dem der
        Nutzer es abgeschaltet hat."""
        wanted = [role for role in roles if role not in GUESTS and not is_examiner(role)]
        if self._board is None or not office.carries_on or not wanted:
            return {}
        try:
            overview = self._board.look(office.id)
            handovers = self._board.handovers(office.id)
            begun = self._board.begun(office.id)
        except BoardError:
            return {}  # Dass das Board nicht lesbar ist, sagt schon die Quelle „Board“.
        here = self.here()
        found = {role: left_by(role, overview.contents, handovers, begun, here) for role in wanted}
        return {role: left for role, left in found.items() if left}

    def here(self) -> frozenset[str]:
        """Wer da ist, behält seine Karten."""
        return present(self._people())
