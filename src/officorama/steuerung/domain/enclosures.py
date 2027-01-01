"""Was der Nutzer an eine Nachricht hängt: wie es heißt, wie es darin steht und wie lange es
bleibt."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import PureWindowsPath

from officorama.shared.language import Language, sentence, speaking

LARGEST = 25 * 1024 * 1024
"""So viele Bytes darf ein Anhang haben: 25 MB."""
MOST = 5
"""So viele gehen an eine Nachricht. Auch mit langen Pfaden kommt sie dann noch ganz an."""
KEPT = timedelta(days=7)
ROOM = 1024**3
"""So viele Bytes haben alle zusammen: 1 GB."""

ENCLOSURE = re.compile(r"([0-9]+)-[0-9a-f]+\.[a-z0-9]{1,10}")
"""Name eines Anhangs: wann er abgelegt wurde (Millisekunden), etwas Zufälliges und die Endung."""

_PICTURES = {"png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff", "gif": b"GIF8"}
_PICTURE_ENDINGS = {*_PICTURES, "jpeg", "webp"}
_ENDING = re.compile(r"[a-z0-9]{1,10}")
_UNKNOWN = "bin"


class TooLargeError(Exception):
    """Der Anhang hat mehr als `LARGEST` Bytes."""


class EmptyEnclosureError(Exception):
    """In der Datei steht nichts."""


class UnknownEnclosureError(Exception):
    """Diesen Anhang gibt es nicht (mehr)."""


@dataclass(frozen=True, slots=True)
class Stored:
    name: str
    size: int


def name_of(file: str, data: bytes, at: datetime, secret: str) -> str:
    """Unter diesem Namen liegt er im Ordner. Von dem der Datei bleibt höchstens die Endung."""
    return f"{int(at.timestamp() * 1000)}-{secret}.{_ending(file, data)}"


def _ending(file: str, data: bytes) -> str:
    """Bei Bildern zählt der Inhalt: An einer Datei, die nur so heißt, scheiterte die Sitzung."""
    for picture, begin in _PICTURES.items():
        if data.startswith(begin):
            return picture
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    _, dot, own = file.rpartition(".")
    own = own.lower()
    if not dot or not _ENDING.fullmatch(own) or own in _PICTURE_ENDINGS:
        return _UNKNOWN
    return own


def with_enclosures(text: str, paths: Sequence[str], language: Language = Language.GERMAN) -> str:
    """Was die Sitzung liest. Die vollen Pfade stehen am Ende, je einer in einer Zeile."""
    if not paths:
        return text
    return "\n\n".join(filter(None, (text, _mark(language) + "\n".join(paths))))


def _mark(language: Language) -> str:
    """Damit beginnt, was die Sitzung ansehen soll."""
    return speaking(language)(sentence("to_session.enclosed")) + "\n"


def without_enclosures(text: str) -> tuple[str, tuple[str, ...]]:
    """Wieder zerlegt: was der Nutzer schrieb, und die Namen der Anhänge."""
    for each in map(_mark, Language):
        words, mark, paths = text.rpartition(each)
        names = tuple(PureWindowsPath(path).name for path in paths.split("\n"))
        if mark and all(map(ENCLOSURE.fullmatch, names)):
            return words.removesuffix("\n\n"), names
    return text, ()


def superfluous(stored: Iterable[Stored], now: datetime) -> tuple[str, ...]:
    """Was zu alt ist, und vom Rest das Älteste, bis alles in `ROOM` passt."""
    oldest = int((now - KEPT).timestamp() * 1000)
    gone: list[str] = []
    room = ROOM
    ours = ((ENCLOSURE.fullmatch(each.name), each) for each in stored)
    dated = ((int(found[1]), each) for found, each in ours if found)
    for written, each in sorted(dated, key=lambda row: (row[0], row[1].name), reverse=True):
        room -= each.size
        if room < 0 or written < oldest:
            gone.append(each.name)
    return tuple(gone)
