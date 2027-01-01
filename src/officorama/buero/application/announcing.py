"""Sagt laufenden Sitzungen still, wenn sich die Rollen ihres Büros ändern (docs/spec.md, Abschnitt
10). Geweckt wird dafür niemand."""

import logging
from collections.abc import Callable

from officorama.board.domain.roster import Roster, called
from officorama.buero.application.commands import Commands
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.role_news import words_for
from officorama.buero.domain.state import Readings
from officorama.buero.ports.roles import UnknownPersonError
from officorama.steuerung.domain.post import NotSteerableError

logger = logging.getLogger(__name__)


class Announcing:
    def __init__(self, commands: Commands, readings: Callable[[], Readings]) -> None:
        self._commands = commands
        self._readings = readings

    def tell(self, identifier: str, before: Roster, after: Roster) -> None:
        """Wer nicht zu erreichen ist, liest es beim nächsten Mal in seinem Einstieg."""
        readings = self._readings()
        for office in readings.offices:
            if office.id != identifier:
                continue
            crew = crew_of(office, readings.teams.get(identifier))
            for person in readings.people:
                if person.office != identifier or not person.mailbox or person.mute:
                    continue
                role = called(after, crew.called(person.role)) if person.role else None
                if words := words_for(role, before, after, office.language):
                    try:
                        self._commands.hint(person.id, words)
                    except (NotSteerableError, UnknownPersonError, OSError) as error:
                        logger.info("Der Hinweis auf eine Rolle ging nicht hinaus: %s", error)
