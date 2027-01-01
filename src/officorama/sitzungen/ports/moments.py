"""In einem Protokoll nachschlagen, was zu einer bestimmten Zeit geschah."""

from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Protocol

from officorama.sitzungen.domain.events import Entry


class Moments(Protocol):
    def between(self, session: str, begin: datetime, end: datetime) -> Iterator[Sequence[Entry]]:
        """Je verstandene Zeile aus dieser Zeit ihre Einträge, in der Reihenfolge der Datei.

        Liest nur die Umgebung der Stelle und nie mehr als eine feste Menge; was dann noch käme,
        fehlt. Ohne Protokoll kommt nichts. Wirft `OSError`, wenn es sich nicht lesen lässt.
        """
        ...
