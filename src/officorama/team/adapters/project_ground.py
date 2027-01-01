"""Sieht nach, was im Projekt liegt. Geöffnet wird nichts."""

import contextlib
import os
from collections.abc import Iterator
from itertools import islice
from pathlib import Path

from officorama.shared.texts import mended
from officorama.team.ports.ground import Ground

_MOST_IN_FOLDER = 500
_MOST_FOLDERS = 50
"""Mehr braucht es nicht, um ein Projekt zu erkennen, und ein Netzlaufwerk ist langsam."""
_FOREIGN = ("node_modules", "vendor", "venv", "__pycache__", "build", "dist", "target")
"""Fremdes und Gebautes: Was darin liegt, sagt nichts über das Projekt."""


class ProjectGround(Ground):
    def __init__(self, project: Path) -> None:
        self._project = project

    def names(self) -> tuple[str, ...] | None:
        try:
            top = sorted(_inside(self._project))
        except OSError:
            return None
        found = list(top)
        for folder in [name for name in top if name.endswith("/")][:_MOST_FOLDERS]:
            with contextlib.suppress(OSError):  # Den darf eben niemand lesen.
                found += [f"{folder}{name}" for name in _inside(self._project / folder)]
        return tuple(map(mended, found))


def _inside(folder: Path) -> Iterator[str]:
    """Verweisen auf Ordner folgt niemand: Sie führen womöglich aus dem Projekt hinaus."""
    with os.scandir(folder) as entries:
        for entry in islice(entries, _MOST_IN_FOLDER):
            if entry.name.startswith(".") or entry.name.casefold() in _FOREIGN:
                continue
            real = entry.is_dir(follow_symlinks=False) and not entry.is_junction()
            yield f"{entry.name}/" if real else entry.name
