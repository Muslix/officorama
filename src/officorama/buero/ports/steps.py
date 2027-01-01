"""Wo steht, was eine Person vor ihrer Karte tun soll. Ihr Einstieg liest es dort."""

from typing import Protocol

from officorama.board.domain.catching_up import CatchUp
from officorama.board.domain.same_files import Work


class StepNotes(Protocol):
    def note(self, person: str, step: CatchUp | None) -> None:
        """`None`: Es gibt nichts zu tun. Wirft `OSError`."""
        ...


class FolderNotes(Protocol):
    def note(self, person: str, folder: str) -> None:
        """In welchem Ordner sie gerade baut. Wirft `OSError`."""
        ...


class WorkNotes(Protocol):
    def note(self, office: str, work: Work) -> None:
        """Woran dort gearbeitet wird, für alle, die sich selbst eine Karte nehmen. Wirft
        `OSError`."""
        ...
