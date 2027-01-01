"""Liest eine Datei mit, an die immer nur angehängt wird: erst Anfang und Ende, danach das Neue."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from officorama.shared.places import LARGEST_BITE, OpenFile, Place, place_at, whole_lines

PIECE = 1024 * 1024
"""So viel lesen wir beim Einstieg vom Anfang und ebenso viel vom Ende."""


@dataclass(frozen=True, slots=True)
class Lines:
    """Neue ganze Zeilen. Eine halbe am Ende bleibt liegen, bis ihr Rest da ist."""

    begin: list[bytes]
    """Beim Einstieg in eine große Datei ihr Anfang. Bis `lines` fehlt dann ein Stück."""
    lines: list[bytes]
    afresh: bool
    """Es sind Anfang und Ende einer Datei, die wir noch nicht oder anders kannten."""


class Tail:
    def __init__(self) -> None:
        self._place: Place | None = None
        self._size: int | None = None
        """So groß war die Datei, als wir alles gelesen hatten."""

    def read(
        self, path: Path, open_file: OpenFile, enough: Callable[[list[bytes]], bool]
    ) -> Lines | None:
        """`None`, wenn keine ganze Zeile dazukam. Sagt das Ende beim Einstieg nicht `enough`, lesen
        wir ein größeres Stück davon."""
        size = path.stat().st_size
        if size == self._size:
            return None
        with open_file(path) as file:
            begin: list[bytes] = []
            begun = None
            place, afresh = self._place, False
            if place is None or not place.is_in(file):
                afresh = True
                place = Place(0, b"", torn=False)
                if size > 2 * PIECE:
                    file.seek(0)
                    begun, begin = whole_lines(place, file.read(PIECE))
                    for piece in (PIECE, LARGEST_BITE):
                        place = place_at(file, max(begun.offset, size - piece))
                        file.seek(place.offset)
                        if enough(whole_lines(place, file.read(size - place.offset))[1]):
                            break
            file.seek(place.offset)
            data = file.read(min(LARGEST_BITE, max(0, size - place.offset)))
        # Erst jetzt merken: Schlägt das Lesen fehl, versucht es die nächste Runde noch einmal.
        self._size = size if place.offset + len(data) >= size else None
        behind, lines = whole_lines(place, data)
        if begun and place.offset == begun.offset:  # Das größere Stück reicht bis zum Anfang.
            begin, lines = [], begin + lines
        if afresh and not (begin or lines) and len(data) < LARGEST_BITE:
            return None  # Eine eben angelegte Datei: Der Einstieg kommt noch.
        self._place = behind
        return Lines(begin, lines, afresh) if afresh or lines else None


def written_at(path: Path) -> float:
    """0, wenn die Datei gerade verschwindet."""
    try:
        return path.stat().st_mtime
    except OSError:
        return 0
