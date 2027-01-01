"""Der Nutzer hängt Ordner an, benennt sie um und nimmt sie wieder aus der Liste."""

from collections.abc import Callable
from typing import Protocol

from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Office
from officorama.sitzungen.domain.places import Place
from officorama.steuerung.domain.models import ModelChoice


class FolderDialog(Protocol):
    def choose(self) -> str | None:
        """Zeigt den Ordnerdialog und wartet auf den Nutzer. `None`, wenn er abbricht.

        Wirft `OSError`, wenn er sich nicht zeigen lässt.
        """
        ...


class Attachments(Protocol):
    """Was sich nicht speichern lässt, wirft `OSError` oder `SourceError` und gilt dann nicht."""

    @property
    def dialog(self) -> FolderDialog | None:
        """`None`, wo es keinen gibt."""
        ...

    def open(self, folder: str) -> str:
        """Liefert die Kennung des Büros, auch wenn der Ordner schon angehängt war.

        Wirft `FolderRefusedError`.
        """
        ...

    def rename(self, office: str, name: str) -> None:
        """Leer heißt: wieder wie der Ordner. Wirft `UnknownOfficeError`."""
        ...

    def choose_model(self, office: str, role: str | None, choice: ModelChoice) -> None:
        """Gilt ab dem nächsten Start. Ohne Rolle für alle im Büro. Wirft `UnknownOfficeError`."""
        ...

    def choose_outfit(self, office: str, role: str, outfit: Outfit | None) -> None:
        """Was auf dem Tisch einer eigenen Rolle steht; `None`: wieder neutral. Wirft
        `UnknownOfficeError`."""
        ...

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        """Lesen, ändern und speichern in einem. Was `change` wirft, kommt hier heraus, und dann
        bleibt alles, wie es war. Wirft `UnknownOfficeError`."""
        ...

    def close(self, office: str) -> None:
        """Nimmt nur den Ordner aus der Liste. Wirft `UnknownOfficeError`."""
        ...

    def recent(self) -> tuple[Place, ...]:
        """Wo zuletzt eine Sitzung lief und noch kein Büro ist, das Neueste zuerst."""
        ...
