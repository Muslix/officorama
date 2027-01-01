"""In welchem Ordner eine Person gerade baut.

Ihr Werkzeug läuft da, wo ihre Sitzung begann. Zieht sie danach in einen anderen Worktree um, weiß
das nur das Büro. Der Ordner vom Anfang zählt daneben nur, wenn er ein eigener Worktree ist.
Ebenso weiß nur das Büro, was im Hintergrund noch läuft und wer sonst noch in dem Ordner arbeitet.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

from officorama.board.adapters.access_files import FOLDER
from officorama.board.domain.evidence import Around

FRESH = timedelta(minutes=2)
"""Älteres gilt nicht mehr: Dann ist das Büro zu, oder es sah eben nicht hin."""


class FolderFiles:
    def __init__(self, own: Path) -> None:
        self._folder = own / FOLDER

    def note(self, person: str, folder: str) -> None:
        """Wirft `OSError`, wenn es nicht geht."""
        self._folder.mkdir(parents=True, exist_ok=True)
        self._path(person).write_text(folder, encoding="utf-8")

    def of(self, person: str) -> Path | None:
        """`None`, wenn dort nichts steht oder es den Ordner nicht mehr gibt."""
        try:
            folder = Path(self._path(person).read_text(encoding="utf-8"))
            return folder if folder.is_absolute() and folder.is_dir() else None
        except OSError, ValueError:
            return None

    def note_around(self, person: str, around: Around, at: datetime) -> None:
        """Wirft `OSError`, wenn es nicht geht."""
        self._folder.mkdir(parents=True, exist_ok=True)
        noted = {
            "zeit": at.isoformat(),
            "befehle": list(around.commands),
            "geteilt": around.shared,
        }
        self._around(person).write_text(json.dumps(noted, ensure_ascii=False), encoding="utf-8")

    def around(self, person: str, now: datetime) -> Around | None:
        """`None`, wenn das Büro nichts hinlegte, das noch gilt."""
        try:
            raw: object = json.loads(self._around(person).read_bytes())
            noted = cast("dict[str, object]", raw) if isinstance(raw, dict) else {}
            if now - datetime.fromisoformat(str(noted["zeit"])) > FRESH:
                return None
            commands = cast("list[object]", noted["befehle"])
            return Around(tuple(map(str, commands)), shared=noted["geteilt"] is True)
        except OSError, ValueError, KeyError, TypeError:
            return None

    def _around(self, person: str) -> Path:
        return self._folder / f"{person}.umfeld.json"

    def _path(self, person: str) -> Path:
        return self._folder / f"{person}.ordner.txt"
