"""Wo steht, was der Nutzer eingestellt hat."""

from collections.abc import Callable, Mapping
from typing import Protocol

from officorama.buero.domain.readings import Offices
from officorama.buero.domain.settings import Plain, Setting
from officorama.shared.language import Sentence


class SettingsMemory(Protocol):
    @property
    def place(self) -> str | None:
        """Die Datei, damit der Nutzer sie findet; `None`, wo es keine gibt."""
        ...

    @property
    def adopts(self) -> bool:
        """Ob hierher umzieht, was sich früher der Browser merkte. In die Vorführung nicht: Ihr
        Gedächtnis endet mit ihr."""
        ...

    @property
    def saves(self) -> int:
        """Steigt mit jedem Speichern, gleich von wo im Büro. Für jeden Takt, darum ohne Datei."""
        ...

    def offices(self) -> Offices:
        """Was gerade dasteht, nicht was eine Quelle zuletzt las. Wirft `SourceError`."""
        ...

    def locked(self) -> str | Sentence | None:
        """Warum sich gerade nichts ändern lässt: Die Datei ist nicht zu verstehen oder neuer."""
        ...

    def chosen(self, setting: Setting) -> Plain | None:
        """Was der Nutzer gewählt hat; `None`, wenn nichts oder nichts Verständliches dasteht."""
        ...

    def keep(
        self,
        values: Mapping[Setting, Plain | None],
        change: Callable[[Offices], Offices] | None = None,
    ) -> None:
        """Alles auf einmal oder gar nichts, `change` für die Büros. `None` heißt: wieder die
        Voreinstellung.

        Wirft `OSError` oder `SourceError`, wenn es sich nicht speichern lässt.
        """
        ...


class Autostart(Protocol):
    """Ob Windows das Büro beim Anmelden öffnet."""

    def on(self) -> bool: ...

    def turn(self, on: bool) -> None:
        """Wirft `OSError`, wenn es nicht geht."""
        ...
