"""Die Anhänge unter `%LOCALAPPDATA%\\Officorama\\anhang`, nie im Ordner eines Projekts."""

import contextlib
from pathlib import Path

from officorama.steuerung.domain.enclosures import ENCLOSURE, Stored, UnknownEnclosureError
from officorama.steuerung.ports.enclosures import Enclosures


class EnclosureFolder(Enclosures):
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def keep(self, name: str, data: bytes) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        try:
            (self._folder / name).write_bytes(data)
        except OSError:  # Etwa weil die Platte voll ist: Ein halbes Bild nützt niemandem.
            self.remove(name)
            raise

    def path(self, name: str) -> str:
        path = self._folder / name
        # Zuerst der Name: Was keiner von unseren ist, wird gar nicht erst gesucht.
        if not ENCLOSURE.fullmatch(name) or not path.is_file():
            raise UnknownEnclosureError
        return str(path)

    def all(self) -> tuple[Stored, ...]:
        found: list[Stored] = []
        with contextlib.suppress(OSError):  # Den Ordner gibt es erst mit dem ersten Anhang.
            for path in self._folder.iterdir():
                with contextlib.suppress(OSError):
                    found.append(Stored(path.name, path.stat().st_size))
        return tuple(found)

    def remove(self, name: str) -> None:
        with contextlib.suppress(OSError):
            (self._folder / name).unlink(missing_ok=True)
