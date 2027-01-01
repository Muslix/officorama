"""Die Schlange liegt in einer Datei, damit Büro, Werkzeug und Befehl dieselbe sehen."""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Protocol

from officorama.plaetze.domain.line import Request
from officorama.shared.language import SpokenError


class LineError(SpokenError):
    """Die Datei ist gerade nicht zu lesen oder zu schreiben."""


class Sheet(Protocol):
    """Was in einem Zug geschieht: ganz oder gar nicht, und niemand kommt dazwischen."""

    def requests(self) -> tuple[Request, ...]: ...

    def find(self, request: str) -> Request | None: ...

    def put(self, request: Request) -> None: ...

    def drop(self, requests: Iterable[str]) -> None: ...

    def looked(self) -> datetime | None:
        """Wann das Büro zuletzt nachsah; `None`, wenn noch nie."""
        ...

    def look(self, at: datetime) -> None: ...


class LineStore(Protocol):
    def changing(self) -> AbstractContextManager[Sheet]:
        """Wirft `LineError`."""
        ...

    def mark(self) -> object:
        """Ändert sich, sobald jemand etwas hineinschreibt; `None`, solange es keine gibt."""
        ...


type Wait = Callable[[float], None]
