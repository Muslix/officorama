"""Stellen in einer Datei, an die immer nur angehängt wird: merken, wiedererkennen, weiterlesen."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

type OpenFile = Callable[[Path], BinaryIO]

LARGEST_BITE = 8 * 1024 * 1024
"""So viel lesen wir höchstens auf einmal."""
ANCHOR = 64
"""An so vielen Bytes vor der gemerkten Stelle erkennen wir die Datei wieder."""


@dataclass(frozen=True, slots=True)
class Place:
    """Eine Stelle in einer Datei und woran wir sie wiedererkennen."""

    offset: int
    anchor: bytes
    """Was unmittelbar davor steht."""
    torn: bool
    """Sie liegt mitten in einer Zeile, deren Anfang wir nicht haben."""

    def is_in(self, file: BinaryIO) -> bool:
        """Ob es noch dieselbe Datei ist."""
        return before(file, self.offset, len(self.anchor)) == self.anchor


def place_at(file: BinaryIO, offset: int) -> Place:
    anchor = before(file, offset, ANCHOR)
    return Place(offset, anchor, torn=offset > 0 and not anchor.endswith(b"\n"))


def before(file: BinaryIO, offset: int, length: int) -> bytes:
    begin = max(0, offset - length)
    file.seek(begin)
    return file.read(offset - begin)


def whole_lines(place: Place, data: bytes) -> tuple[Place, list[bytes]]:
    """Nimmt die ganzen Zeilen. Eine halbe am Ende bleibt liegen, bis ihr Rest da ist."""
    end = data.rfind(b"\n") + 1
    if end == 0 and len(data) < LARGEST_BITE:
        return place, []
    # Ohne Zeilenende ist es eine Zeile, die nie auf einmal hineinpasst: Wir übergehen sie.
    taken = data[:end] if end else data
    anchor = (place.anchor + taken[-ANCHOR:])[-ANCHOR:]
    lines = data[:end].split(b"\n")[:-1]
    return (
        Place(place.offset + len(taken), anchor, torn=end == 0),
        lines[1:] if place.torn else lines,
    )
