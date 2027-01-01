"""Woran in einem Büro gearbeitet wird, für das Werkzeug `nehmen` (docs/adr/0091).

Das Werkzeug ist ein Prozess für einen Aufruf und fragt Git nicht nach allen Branches. Das Büro weiß
es ohnehin und schreibt es neben die Zugänge. Ist es zu, veraltet die Datei: Dann zählt nur noch,
was am Board steht, und welche Dateien ohnehin alle ändern.
"""

import json
import os
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

from officorama.board.adapters.access_files import FOLDER
from officorama.board.adapters.own_json import own_json
from officorama.board.domain.same_files import NO_WORK, Ground, Work

VALID = timedelta(minutes=10)
"""So lange gilt, was Git sah. Das offene Büro schreibt es öfter neu."""


class WorkFiles:
    def __init__(self, own: Path, now: Callable[[], datetime]) -> None:
        self._folder = own / FOLDER
        self._now = now

    def note(self, office: str, work: Work) -> None:
        """Wirft `OSError`, wenn es nicht geht."""
        noted = {
            "stand": self._now().isoformat(),
            "gemeinsame_dateien": work.rules,
            "orte": [
                {
                    "branch": each.branch,
                    "worktree": each.worktree,
                    "dateien": sorted(each.files),
                    "offen": sorted(each.uncommitted),
                    "personen": sorted(each.people),
                    "da": sorted(each.present),
                }
                for each in work.grounds
            ],
        }
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._path(office)
        fresh = path.with_suffix(".neu")
        fresh.write_text(json.dumps(noted, ensure_ascii=False), encoding="utf-8")
        os.replace(fresh, path)  # Sonst läse ein Werkzeug vielleicht nur die Hälfte.

    def of(self, office: str) -> Work:
        """`NO_WORK`, wenn dort nichts steht oder es nicht zu verstehen ist: `nehmen` geht immer."""
        try:
            noted = cast("dict[str, Any]", own_json(self._path(office)))
            age = self._now() - datetime.fromisoformat(noted["stand"])
            grounds = tuple(map(_ground, noted["orte"])) if age <= VALID else ()
            return Work(grounds, tuple(map(str, noted["gemeinsame_dateien"])))
        except KeyError, TypeError, ValueError:
            return NO_WORK

    def _path(self, office: str) -> Path:
        return self._folder / f"{office}.dateien.json"


def _ground(noted: dict[str, Any]) -> Ground:
    files, uncommitted, people, present = (
        frozenset(map(str, noted[key])) for key in ("dateien", "offen", "personen", "da")
    )
    return Ground(files, noted["branch"], noted["worktree"], people, uncommitted, present)
