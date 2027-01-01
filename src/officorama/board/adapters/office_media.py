"""Ob der Nutzer eine Datei im Büro ansehen kann, von der eine Sitzung spricht (ADR 0067).

Wo das Projekt liegt und welche Ordner der Nutzer dazunahm, steht in `einstellungen.json`. Die Datei
schreibt nur das Büro, und das kann gerade zu sein. Gelesen wird hier keine Mediendatei, nur
nachgesehen, ob es sie gibt.
"""

import os
from pathlib import Path
from typing import cast

from officorama.board.adapters.own_json import own_json
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.ports.media import Media
from officorama.mediathek.domain.media import is_absolute, is_below, kind_of, suffix_of
from officorama.mediathek.domain.naming import Ground
from officorama.shared.office import office_id

SETTINGS = "einstellungen.json"


class OfficeMedia(Media):
    def __init__(self, own: Path, office: str) -> None:
        self._own = own
        self._office = office

    def __call__(self, written: str) -> str:
        written = written.strip()
        ground = self._ground()
        if ground is None:
            raise RefusedError(Reason.FILES_UNKNOWN, file=written)
        if kind_of(written.replace("\\", "/")) is None:
            raise RefusedError(Reason.FILE_NO_MEDIUM, file=written)
        path = ground.path_of(written)
        if path is None:
            raise RefusedError(Reason.FILE_OUTSIDE, file=written)
        if not _is_there(ground, path):
            raise RefusedError(Reason.FILE_MISSING, file=written)
        return path

    def _ground(self) -> Ground | None:
        """`None`, wenn dort nichts von diesem Büro steht."""
        for row in _rows(_dict(own_json(self._own / SETTINGS)).get("bueros")):
            folder = _dict(row).get("ordner")
            if isinstance(folder, str) and folder and office_id(folder) == self._office:
                added = _rows(_dict(_dict(row).get("mediathek")).get("dazu"))
                texts = (each.replace("\\", "/") for each in added if isinstance(each, str))
                return Ground(folder, tuple(each for each in texts if each))
        return None


def _is_there(ground: Ground, path: str) -> bool:
    """Eine Verknüpfung nach draußen zählt nicht, wie beim Öffnen."""
    homes = [each for each in ground.added if is_absolute(each) and is_below(path, each)]
    home = Path(ground.folder) / max(homes, key=len, default="")
    try:
        real = Path(os.path.realpath(Path(ground.folder) / path))
        inside = real.is_relative_to(os.path.realpath(home))
        return inside and suffix_of(real.name) == suffix_of(path) and real.is_file()
    except OSError, ValueError:  # Etwa ein halbes Emoji im Namen.
        return False


def _dict(raw: object) -> dict[str, object]:
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def _rows(raw: object) -> list[object]:
    return cast("list[object]", raw) if isinstance(raw, list) else []
