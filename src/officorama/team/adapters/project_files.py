"""Liest Dateien unter `docs` eines Projekts und öffnet sie nur, wenn sie sich geändert haben.

Sie gehören dem Team, das sie gerade beschreibt: `open_file` muss sie so öffnen, dass andere sie
dabei umbenennen und ersetzen können. Geschrieben wird hier nie.
"""

import codecs
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from officorama.team.ports.project import Page, UnreadableError

type OpenFile = Callable[[Path], BinaryIO]

LARGEST = 1024 * 1024
"""So groß wird keine Datei, die Menschen von Hand pflegen."""


class ProjectFiles:
    def __init__(self, project: Path, open_file: OpenFile) -> None:
        self._docs = project / "docs"
        self._open = open_file
        self._pages: dict[str, tuple[tuple[int, int], Page]] = {}
        """Je Datei Änderungszeit und Größe, als wir sie gelesen haben."""

    def page(self, name: str) -> Page | None:
        path = self._docs / name
        try:
            status = path.stat()
            version = (status.st_mtime_ns, status.st_size)
            known = self._pages.get(name)
            if known and known[0] == version:
                return known[1]
            with self._open(path) as file:
                data = file.read(LARGEST + 1)
            page = Page(_text(data), datetime.fromtimestamp(status.st_mtime, UTC).astimezone())
        except FileNotFoundError, NotADirectoryError:
            return None
        except (OSError, ValueError) as error:
            raise UnreadableError(type(error).__name__) from error
        self._pages[name] = (version, page)
        return page


def _text(data: bytes) -> str:
    """UTF-8, oder UTF-16, wie es `>` in der PowerShell von Windows schreibt."""
    if len(data) > LARGEST:
        raise ValueError("zu groß")  # kein Text: Gesagt wird nur die Art des Fehlers.
    utf_16 = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    return data.decode("utf-16" if utf_16 else "utf-8-sig")
