"""Bilder, Filme und Klänge, die eine Sitzung an eine Frage oder Meldung hängt."""

from typing import Protocol


class Media(Protocol):
    def __call__(self, written: str) -> str:
        """Prüft, ob der Nutzer sie im Büro ansehen kann, und liefert den Pfad, wie er am Board
        steht. Wirft `RefusedError` und nennt darin die Datei."""
        ...
