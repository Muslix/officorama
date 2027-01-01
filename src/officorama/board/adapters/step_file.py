"""Dass eine Person vor ihrer Karte erst den Hauptbranch einholen soll, für ihren Einstieg.

Das weiß nur das Büro, denn der Einstieg fragt kein Git. Es schreibt die Datei neben ihren Zugang,
sobald sich etwas daran ändert, und nimmt sie wieder weg. Ist das Büro zu, kann sie veraltet sein:
Dann holt die Sitzung nichts herein, was sie nicht schon hat.
"""

import json
from pathlib import Path
from typing import cast

from officorama.board.adapters.access_files import FOLDER
from officorama.board.domain.catching_up import CatchUp


class StepFiles:
    def __init__(self, own: Path) -> None:
        self._folder = own / FOLDER

    def note(self, person: str, step: CatchUp | None) -> None:
        """Wirft `OSError`, wenn es nicht geht."""
        path = self._folder / f"{person}.aufholen.json"
        if step is None:
            path.unlink(missing_ok=True)
            return
        self._folder.mkdir(parents=True, exist_ok=True)
        noted = {
            "branch": step.branch,
            "hauptbranch": step.main,
            "hinter": step.behind,
            "dateien": list(step.files),
        }
        path.write_text(json.dumps(noted, ensure_ascii=False), encoding="utf-8")

    def of(self, person: str) -> CatchUp | None:
        """`None` auch, wenn die Datei nicht zu verstehen ist: Der Einstieg kommt trotzdem."""
        try:
            raw: object = json.loads((self._folder / f"{person}.aufholen.json").read_bytes())
        except OSError, ValueError:
            return None
        noted = cast("dict[str, object]", raw) if isinstance(raw, dict) else {}
        branch, main, behind = (noted.get(key) for key in ("branch", "hauptbranch", "hinter"))
        files = noted.get("dateien")
        if not (isinstance(branch, str) and isinstance(main, str) and isinstance(behind, int)):
            return None
        names = cast("list[object]", files) if isinstance(files, list) else []
        return CatchUp(branch, main, behind, tuple(map(str, names)))
