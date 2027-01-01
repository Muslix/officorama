"""Bausteine für Tests rund um die Mediathek."""

import os
import time
import wave
from collections.abc import Iterable
from io import BytesIO
from pathlib import Path

from PIL import Image

from officorama.mediathek.adapters.project_media import ProjectMedia
from officorama.mediathek.domain.library import Library, arranged
from officorama.mediathek.domain.media import File
from officorama.mediathek.domain.order import Order


def file(path: str, size: int = 1, changed: int = 0) -> File:
    return File(path, size, changed)


def library(*paths: str, json: Iterable[str] = (), order: Order | None = None) -> Library:
    files, descriptions = [file(path) for path in paths], [file(path) for path in json]
    return arranged(files, descriptions, order or Order())


def names(found: Library) -> dict[str, list[str]]:
    """Je Gruppe die Namen der Einträge."""
    return {shelf.group.name: [entry.name for entry in shelf.entries] for shelf in found.shelves}


def picture(width: int = 8, height: int = 6, kind: str = "PNG", mode: str = "RGBA") -> bytes:
    data = BytesIO()
    Image.new(mode, (width, height), 120 if mode == "L" else "red").save(data, kind)
    return data.getvalue()


def film(count: int = 3, kind: str = "WEBP") -> bytes:
    """Ein Bild, das sich bewegt."""
    data = BytesIO()
    frames = [Image.new("RGB", (8, 6), (80 * index, 0, 0)) for index in range(count)]
    frames[0].save(data, kind, save_all=True, append_images=frames[1:], duration=100, loop=0)
    return data.getvalue()


def sound(seconds: float = 0.5) -> bytes:
    data = BytesIO()
    with wave.open(data, "wb") as written:
        written.setnchannels(1)
        written.setsampwidth(1)
        written.setframerate(8000)
        written.writeframes(bytes(int(8000 * seconds)))
    return data.getvalue()


def there(folders: Iterable[str]) -> frozenset[str]:
    return frozenset(folder for folder in folders if Path(folder).is_dir())


def project(folder: Path, with_git: bool = True) -> ProjectMedia:
    return ProjectMedia(folder, lambda path: path.open("rb"), there, with_git)


def put(folder: Path, *paths: str, data: bytes = b"x") -> None:
    for path in paths:
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def settle(folder: Path) -> None:
    """Als wäre hier seit einer Minute nichts mehr geschehen."""
    before = time.time() - 60
    for path in (folder, *folder.rglob("*")):
        if path.is_dir():
            os.utime(path, (before, before))
