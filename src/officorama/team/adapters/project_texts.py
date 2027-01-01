"""Die Texte, an denen man die Sprache eines Projekts erkennt. Hier wird nur gelesen."""

import contextlib
from collections.abc import Iterator
from pathlib import Path

from officorama.team.adapters.project_files import OpenFile

_NAMES = ("CLAUDE.md", "README.md", "readme.md", "README.txt", "README")
_ENOUGH = 64 * 1024


def texts_of(project: Path, open_file: OpenFile) -> Iterator[str]:
    """Nur der Anfang jeder Datei, und nur so viele, wie jemand wissen will."""
    for name in _NAMES:
        with contextlib.suppress(OSError):  # Dann hilft die nächste.
            with open_file(project / name) as file:
                text = file.read(_ENOUGH).decode("utf-8", "replace")
            yield text
