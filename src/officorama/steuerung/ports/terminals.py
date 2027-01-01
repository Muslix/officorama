"""Was die Steuerung vom Rechner braucht, um Sitzungen zu starten und zu zeigen."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.steuerung.domain.background import Launched


class Terminals(Protocol):
    def claude(self) -> str:
        """Wo `claude` liegt, als `.exe` oder `.cmd`. Wirft `NoClaudeError`."""
        ...

    def open(self, arguments: Sequence[str]) -> None:
        """Startet Windows Terminal, ohne zu warten. Wirft `NoTerminalError` oder `OSError`."""
        ...

    def open_console(self, command: Sequence[str]) -> None:
        """Startet ihn sichtbar in der Konsole, die jedes Windows hat. Wirft `OSError`."""
        ...

    def open_hidden(self, command: Sequence[str]) -> None:
        """Startet ihn in einer eigenen Konsole, deren Fenster niemand sieht. Wirft `OSError`."""
        ...

    def is_visible(self, window: int) -> bool | None:
        """`None`, wenn es kein Fenster einer Konsole mehr ist."""
        ...

    def set_visible(self, window: int, visible: bool) -> None: ...

    def windows(self, processes: Collection[int]) -> Mapping[int, int]:
        """Je Prozess das Fenster, in dem er läuft. Wer keines hat, fehlt."""
        ...

    def bring_to_front(self, window: int) -> None: ...


@dataclass(frozen=True, slots=True)
class Background:
    """Was das Startskript für ein Fenster braucht, das zuerst niemand sieht."""

    session: str
    begun: datetime
    title: str | None
    farewell: str
    """Steht nach einem Fehler im Fenster, das dann offen bleibt."""


class Orders(Protocol):
    """Die Aufträge für das Skript, das im neuen Fenster `claude` startet."""

    def write(
        self,
        mailbox: str,
        program: str,
        arguments: Sequence[str],
        folder: str,
        resume: str | None,
        background: Background | None = None,
        fresh: str | None = None,
    ) -> list[str]:
        """Legt den Auftrag ab und liefert den Befehl, der ihn ausführt. Wirft `OSError`.

        Mit `background` steht er danach auch in `launched`. `fresh` ist die Kennung einer neuen
        Sitzung in einem gewöhnlichen Fenster, für `is_open`."""
        ...

    def launched(self) -> tuple[Launched, ...]:
        """Alle Starts im Hintergrund, von denen wir noch wissen, auch die eines früheren Büros."""
        ...

    def forget(self, mailbox: str) -> None:
        """Dieser Start im Hintergrund ist vorbei oder kam nicht zustande."""
        ...

    def is_open(self, session: str) -> bool:
        """Ob das gewöhnliche Fenster, in dem das Büro diese Sitzung neu begann, noch offen ist.
        Auch das gilt schon, bevor sie in der Sitzungsliste steht."""
        ...

    def is_running(self, session: str) -> bool:
        """Ob das Büro diese Sitzung fortgesetzt hat und ihr Fenster noch offen ist. Das gilt schon,
        bevor sie in der Sitzungsliste steht: Vielleicht wartet dort noch eine Frage."""
        ...
