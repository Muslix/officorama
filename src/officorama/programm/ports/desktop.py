"""Was das Programm von Windows braucht, um sich zu zeigen."""

from pathlib import Path
from typing import Protocol


class Desktop(Protocol):
    def default_browser(self) -> str:
        """Kennung des Standard-Browsers, etwa `MSEdgeHTM`. Leer, wenn sie nicht zu finden ist."""
        ...

    def find(self, program: str) -> Path | None:
        """Wo ein Programm installiert ist."""
        ...

    def run(self, program: Path, argument: str) -> None:
        """Startet es, ohne zu warten. `OSError`, wenn es sich nicht starten lässt."""
        ...

    def open_tab(self, address: str) -> None:
        """Öffnet die Adresse im Standard-Browser, welcher das auch ist."""
        ...

    def bring_to_front(self) -> bool:
        """Holt das offene Fenster nach vorn. `False`, wenn es keines gibt."""
        ...

    def complain(self, text: str) -> None:
        """Zeigt eine Meldung und wartet, bis sie weggeklickt ist."""
        ...
