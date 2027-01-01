"""Protokolle stückweise lesen, vom Ende her und von einer Stelle an."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from officorama.sitzungen.domain.events import Entry


@dataclass(frozen=True, slots=True)
class Stretch:
    """Ein Stück eines Protokolls. Stellen sind Bytes vom Anfang der Datei an."""

    begin: int
    end: int
    """Hinter der letzten ganzen Zeile."""
    lines: Sequence[tuple[int, Sequence[Entry]]] = ()
    """Je verstandene Zeile, wo sie beginnt und was in ihr steht."""
    read: int = 0
    """So viele Bytes wurden dafür gelesen."""


class TalkFiles(Protocol):
    """Jeder Aufruf wirft `OSError`, wenn sich das Protokoll gerade nicht lesen lässt."""

    def size(self, session: str) -> int | None:
        """`None`, wenn sie kein Protokoll (mehr) hat."""
        ...

    def before(self, session: str, end: int, most: int) -> Stretch | None:
        """Ein Stück, das spätestens bei `end` aufhört. Vom Anfang der Datei an ist `begin` 0.

        Mehr als `most` Bytes liest es nie; `None`, wenn darin keine ganze Zeile Platz hat.
        """
        ...

    def after(self, session: str, begin: int) -> Stretch | None:
        """Was hinter `begin` steht; `None`, wenn die Stelle nicht mehr passt.

        Ist die nächste Zeile zu groß, endet das Stück mitten in ihr. Die Stelle passt dann nicht.
        """
        ...
