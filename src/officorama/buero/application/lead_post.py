"""Briefe an die Leitung zu etwas am Board, das der Nutzer eben tat."""

import contextlib
from collections.abc import Callable
from enum import StrEnum

from officorama.buero.application.commands import Commands
from officorama.buero.domain.readings import People
from officorama.buero.domain.responsible import lead_of
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, Sentence, speaking
from officorama.steuerung.domain.post import (
    DeliveredError,
    NotSteerableError,
    UnknownLetterError,
)


class Told(StrEnum):
    """Ob die Leitung davon weiß. Die Werte stehen in der Schnittstelle."""

    YES = "benachrichtigt"
    NO_LEAD = "keine"
    NOT_REACHED = "nicht_erreicht"
    """Sie ist da, aber das Büro kann ihr nicht schreiben."""


class LeadPost:
    """Nicht aus mehreren Threads zugleich: Wer zurücknimmt, muss den Brief davor kennen."""

    def __init__(
        self,
        commands: Commands,
        people: Callable[[], People],
        language_of: Callable[[str], Language],
    ) -> None:
        self._commands = commands
        self._people = people
        self._language_of = language_of
        self._letters: dict[tuple[str, int], tuple[str, str]] = {}
        """Je Nummer, wem das Büro davon schrieb, und welcher Brief es war."""

    def write(self, office: str, number: int, words: Sentence) -> Told:
        lead = lead_of(office, self._people())
        if lead is None:
            return Told.NO_LEAD
        try:
            # In der Sprache des Projekts, nicht in der der Oberfläche.
            text = speaking(self._language_of(office))(words)
            letter = self._commands.write(lead.id, text)
        except UnknownPersonError, NotSteerableError, OSError:
            return Told.NOT_REACHED
        self._letters[office, number] = lead.id, letter
        return Told.YES

    def took_back(self, office: str, number: int) -> bool:
        """Hat die Leitung den Brief noch nicht gelesen, braucht sie keinen zweiten."""
        person, letter = self._letters.pop((office, number), ("", ""))
        with contextlib.suppress(
            UnknownPersonError, NotSteerableError, UnknownLetterError, DeliveredError, OSError
        ):
            self._commands.withdraw(person, letter)
            return True
        return False
