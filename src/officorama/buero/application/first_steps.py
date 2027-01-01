"""Der erste Start: was da ist, was fehlt, und auf Wunsch die Vorführung (ADR 0089)."""

import asyncio
from dataclasses import dataclass

from officorama.buero.application.speech import Speech
from officorama.buero.ports.first_start import Demonstration, FirstStart, Surroundings
from officorama.buero.ports.sources import SourceError
from officorama.steuerung.domain.readiness import Readiness


@dataclass(frozen=True, slots=True)
class Beginning:
    due: bool
    """Hier war noch nie ein Büro offen."""
    claude: Readiness
    surroundings: Surroundings
    demonstration: bool
    """Ob es die Vorführung zu sehen gibt."""


class FirstSteps:
    def __init__(
        self, first: FirstStart, demonstration: Demonstration | None, speech: Speech
    ) -> None:
        self._first = first
        self._demonstration = demonstration
        self._speech = speech

    async def look(self) -> Beginning:
        return await asyncio.to_thread(self._look)

    def _look(self) -> Beginning:
        try:
            due = self._first.never_opened()
        except SourceError:
            due = False  # Dann sagt die Seite, was nicht zu lesen ist.
        return Beginning(
            due, self._first.claude(), self._first.surroundings, self._demonstration is not None
        )

    async def demonstrate(self) -> str | None:
        """Die Adresse der Vorführung; `None`, wo es keine gibt. Wirft `StageError`."""
        if self._demonstration is None:
            return None
        return await asyncio.to_thread(self._demonstration.open, self._speech.language)

    def close(self) -> None:
        if self._demonstration:
            self._demonstration.close()
