"""Die Fenster der Sitzungen, die das Büro im Hintergrund gestartet hat."""

from typing import Protocol


class TerminalRoom(Protocol):
    """`terminal` ist die Kennung aus `Person.terminal`. Gibt es sein Fenster nicht mehr, kommt
    `NoWindowError`. Fremde Fenster rührt niemand an."""

    def in_background(self) -> bool:
        """Ob neue und fortgesetzte Sitzungen ohne sichtbares Fenster beginnen."""
        ...

    def start_in_background(self, wanted: bool) -> None:
        """Gilt ab dem nächsten Start. Wirft `OSError` oder `SourceError`, wenn es sich nicht
        speichern lässt."""
        ...

    def hidden(self) -> int:
        """Wie viele gerade niemand sieht."""
        ...

    def show(self, terminal: str) -> None:
        """Holt es auch nach vorn."""
        ...

    def hide(self, terminal: str) -> None: ...

    def show_all(self) -> int:
        """Auch die, deren Büro gerade nicht offen ist. Liefert, wie viele versteckt waren."""
        ...

    def hide_all(self) -> int: ...
