"""Findet eine Nachricht im Protokoll wieder, von der nur noch Zeit und Anfang bekannt sind."""

from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import datetime, timedelta

from officorama.sitzungen.domain.events import Entry, MessageSent, Told, UserWrote, Woken
from officorama.sitzungen.domain.talk import ReadLetters
from officorama.sitzungen.ports.moments import Moments

BEFORE = timedelta(minutes=1)
"""So weit davor beginnt die Suche: Die Zeilen stehen nicht auf die Sekunde genau in ihrer Folge."""
AFTER = timedelta(minutes=10)
"""Was der Nutzer mitten im Zug schreibt, steht erst im Protokoll, wenn die Sitzung es liest."""


class Recalling:
    """Aus jedem Thread. Gemerkt wird nichts."""

    def __init__(self, files: Moments, letters: ReadLetters) -> None:
        self._files = files
        self._letters = letters

    def whole(
        self, sessions: Sequence[str], at: datetime, by_user: bool, fits: Callable[[str], bool]
    ) -> str | None:
        """`sessions` sind die der Person, die schrieb. Schrieb der Nutzer (`by_user`), dann die
        der Person, die es bekam. `fits` erkennt den Text an seinem Anfang. Wirft `OSError`."""
        nearest: tuple[timedelta, str] | None = None
        for session in reversed(sessions):
            for row in self._files.between(session, at - BEFORE, at + AFTER):
                for moment, text in self._written(row, by_user):
                    apart = abs(moment - at)
                    # Zwei Nachrichten können gleich beginnen: Es gilt, was näher liegt.
                    if (nearest is None or apart < nearest[0]) and fits(text):
                        nearest = apart, text
                if nearest and not nearest[0]:
                    return nearest[1]
        return nearest[1] if nearest else None

    def _written(self, row: Iterable[Entry], by_user: bool) -> Iterator[tuple[datetime, str]]:
        for entry in row:
            match entry:
                case MessageSent(at=at, text=text) if not by_user:
                    yield at, text
                case UserWrote(at=at, text=text) if by_user:
                    yield at, text
                case Woken(at=at, text=text) | Told(at=at, text=text) if by_user:
                    for letter in self._letters(text):
                        yield at, letter.text
                case _:
                    pass
