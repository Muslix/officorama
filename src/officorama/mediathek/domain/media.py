"""Bilder, Klänge und Filme: woran man sie erkennt und als was der Browser sie bekommt."""

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from pathlib import PurePosixPath
from typing import BinaryIO


class Kind(StrEnum):
    IMAGE = "bild"
    SPRITE = "sprite"
    """Bilder, zu denen eine JSON sagt, wie sie zusammengehören."""
    SOUND = "klang"
    FILM = "film"
    """Auch ein bewegtes GIF, WebP oder PNG, siehe `Library.with_moving`."""


SVG = "image/svg+xml"
JSON = "application/json"
WORKTREES = ".claude/worktrees"
"""Dort liegt dasselbe Projekt noch einmal. In der Mediathek steht davon nichts."""

# Fest und nicht aus `mimetypes`: Windows nimmt die Arten dort aus der Registry.
_TYPES = {
    Kind.IMAGE: {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
        ".svg": SVG,
    },
    Kind.SOUND: {
        ".ogg": "audio/ogg",
        ".opus": "audio/ogg",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".flac": "audio/flac",
        ".m4a": "audio/mp4",
        # Die spielt kaum ein Browser. Ohne sie suchte der Nutzer sie hier vergeblich.
        ".aif": "audio/aiff",
        ".aiff": "audio/aiff",
        ".wma": "audio/x-ms-wma",
    },
    Kind.FILM: {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".ogv": "video/ogg",
        ".mov": "video/quicktime",
    },
}
_KINDS = {suffix: kind for kind, types in _TYPES.items() for suffix in types}
SUFFIXES = tuple(_KINDS)
_MEDIA_TYPES = {suffix: media for types in _TYPES.values() for suffix, media in types.items()} | {
    ".json": JSON
}


def suffix_of(path: str) -> str:
    return PurePosixPath(path).suffix.lower()


def kind_of(path: str) -> Kind | None:
    """Nach der Endung: Ein bewegtes WebP ist hier ein Bild. `None`, wenn die Datei hier nichts
    verloren hat."""
    return _KINDS.get(suffix_of(path))


def may_move(path: str) -> bool:
    """Ob in so einer Datei mehrere Bilder stehen können."""
    return suffix_of(path) in {".gif", ".png", ".webp"}


def media_type(path: str) -> str | None:
    return _MEDIA_TYPES.get(suffix_of(path))


def identifier(path: str) -> str:
    """Bleibt gleich, solange die Datei dort liegt. Die Seite kennt nur ihn, nie den Pfad."""
    return sha256(path.casefold().encode("utf-8", "surrogatepass")).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class File:
    path: str
    """Mit `/`, vom Projekt aus gesehen; in einem dazugenommenen Ordner der ganze Pfad."""
    size: int
    changed_ns: int

    @property
    def id(self) -> str:
        return identifier(self.path)

    @property
    def name(self) -> str:
        return PurePosixPath(self.path).name

    @property
    def stem(self) -> str:
        return PurePosixPath(self.path).stem

    @property
    def folder(self) -> str:
        """Leer ganz oben im Projekt."""
        return self.path.rpartition("/")[0]


@dataclass(frozen=True, slots=True)
class Opened:
    """Wer sie bekommt, schließt sie."""

    data: BinaryIO
    size: int


def is_below(path: str, folder: str) -> bool:
    """Windows unterscheidet Groß- und Kleinschreibung nicht. Oben im Projekt liegt alles darin,
    was keinen ganzen Pfad hat."""
    if not folder:
        return not is_absolute(path)
    path, folder = path.casefold(), folder.casefold()
    return path == folder or path.startswith(f"{folder.rstrip('/')}/")


def is_absolute(path: str) -> bool:
    return path.startswith("/") or path[1:2] == ":"
