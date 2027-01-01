"""Legt wiederkehrende Karten ans Board, sobald sie fällig sind (docs/spec.md, Abschnitt 3.9, und
docs/adr/0080-wiederkehrende-karten.md). Dafür startet keine Sitzung, und niemand bekommt eine
Nachricht."""

import logging
from collections.abc import Callable
from datetime import datetime

from officorama.board.application.recurring import RecurringCards
from officorama.board.domain.refusals import BoardError
from officorama.buero.domain.state import Readings

logger = logging.getLogger(__name__)


class Scheduling:
    """`tend` ruft immer derselbe Thread."""

    def __init__(
        self,
        cards: RecurringCards,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._cards = cards
        self._readings = readings
        self._now = now

    def tend(self) -> bool:
        """Eine Runde. `True`, wenn eine fällig war. Ob es so weit ist, sagt schon die letzte
        Lesung: Die Datei öffnet das Büro erst dann."""
        readings, now, changed = self._readings(), self._now(), False
        for office in readings.offices:
            board = readings.at_board.get(office.id)
            if board is None or not any(each.is_due(now) for each in board.recurring):
                continue
            try:
                changed |= self._cards.lay(office.id)
            except BoardError:
                logger.warning("Wiederkehrende Karten: Das Board ist gerade nicht zu beschreiben")
        return changed
