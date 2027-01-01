"""Wo Fassungen eingerichtet werden und wie das Büro von einer zur anderen kommt."""

from collections.abc import Sequence
from typing import Protocol

from officorama.fassung.domain.release import Release
from officorama.fassung.domain.updating import Loss, Notes


class Workshop(Protocol):
    """Jede Methode kann `UpdateError` werfen. Dann gilt weiter, was vorher galt."""

    @property
    def running(self) -> str:
        """Welche Fassung gerade läuft; leer, wenn es niemand weiß."""
        ...

    def notes(self) -> Notes: ...

    def put_off(self, version: str) -> None:
        """Die will der Nutzer jetzt nicht."""
        ...

    def forget_report(self) -> None: ...

    def tidy(self) -> None:
        """Räumt weg, was niemand mehr braucht. Scheitert nie."""
        ...

    def is_ready(self, release: Release) -> bool:
        """Sie ist schon eingerichtet und ausprobiert, vom vorigen Versuch oder von früher."""
        ...

    def load(self, release: Release) -> None:
        """Holt sie, vergleicht die Prüfsumme und packt sie in ihren eigenen Ordner."""
        ...

    def set_up(self, release: Release) -> None:
        """Holt die Pakete dazu."""
        ...

    def try_out(self, release: Release) -> None:
        """Startet sie mit erfundenen Daten und sieht nach, ob sie antwortet."""
        ...

    def save(self) -> str:
        """Sichert die Daten, wie sie jetzt sind, und sagt, unter welchem Namen."""
        ...

    def switch(self, release: Release, saved: str) -> None:
        """Bestellt das Umschalten. Es beginnt, sobald sich das Büro beendet."""
        ...

    def losses(self) -> Sequence[Loss]:
        """Was beim Zurückgehen fehlte. Leer, wenn die Fassung von vorher alles lesen kann."""
        ...

    def back(self) -> None:
        """Wie `switch`, zur vorigen Fassung."""
        ...
