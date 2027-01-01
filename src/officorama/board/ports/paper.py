"""Die lesbare Kopie eines Boards im Ordner seines Projekts."""

from typing import Protocol


class Paper(Protocol):
    def put(self, folder: str, text: str, *, hint: str, empty: bool) -> None:
        """Schreibt nur, wenn es die Datei noch nicht gibt oder das Büro sie selbst geschrieben und
        seitdem niemand geändert hat. Sonst wirft es `BoardError`, und alles bleibt, wie es ist.

        `hint` steht über dem Text, für alle, die ihn ändern wollen.

        `empty`: Am Board hing noch nie etwas. Dann bleibt auch eine eigene mit anderem Inhalt:
        Vielleicht ist `board.db` verloren, und sie ist das Letzte, was man noch lesen kann."""
        ...
