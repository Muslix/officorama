"""Was der Nutzer zu den Sicherungen des Boards einstellt, und wer sie macht."""

from dataclasses import dataclass
from typing import Protocol

from officorama.board.application.copying import Copying
from officorama.board.application.safekeeping import Safekeeping
from officorama.shared.language import Sentence


class SafeFolderError(Exception):
    """In diesen Ordner sichert das Büro nicht."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


class SafetySettings(Protocol):
    """Was sich nicht speichern lässt, wirft `OSError` oder `SourceError` und gilt dann nicht."""

    def choose_folder(self, folder: str | None) -> None:
        """Wo Sicherungen liegen sollen, `None` heißt: beim Büro. Die alten bleiben, wo sie sind.

        Wirft `SafeFolderError`.
        """
        ...

    def want_copy(self, office: str, wanted: bool) -> None:
        """Ob im Projekt eine lesbare Kopie liegen soll. Wirft `UnknownOfficeError`."""
        ...

    def wants_copy(self, office: str) -> bool | None:
        """Was gespeichert ist, `None`, wenn es sich gerade nicht lesen lässt."""
        ...


@dataclass(frozen=True, slots=True)
class Guard:
    keeping: Safekeeping
    copying: Copying
    settings: SafetySettings
