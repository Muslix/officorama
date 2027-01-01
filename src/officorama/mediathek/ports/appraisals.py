"""Wo das Büro merkt, was der Nutzer gesehen und beurteilt hat. Nie im Projekt."""

from typing import Protocol

from officorama.mediathek.domain.verdicts import Memo


class AppraisalMemory(Protocol):
    """`place` ist der Ordner des Projekts."""

    def load(self, place: str) -> Memo | None:
        """`None`, solange er diese Mediathek nie geöffnet hat. Wirft `OSError`."""
        ...

    def save(self, place: str, memo: Memo) -> None:
        """Wirft `OSError`."""
        ...
