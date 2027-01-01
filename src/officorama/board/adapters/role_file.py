"""Was die Rolle einer Person macht, für ihren Einstieg, und in welcher Sprache sie ihn liest.

Das weiß nur das Büro, das eine aus `ABLAUF.md` und dem, was der Nutzer dort eintrug, das andere aus
seinen Einstellungen. Es schreibt beides beim Start der Sitzung neben ihren Zugang.
"""

import json
from pathlib import Path
from typing import cast

from officorama.board.domain.actors import Actor
from officorama.shared.language import Language


def note_role(folder: Path, person: str, role: str, does: str, language: Language) -> None:
    noted = {"rolle": role, "macht": does, "sprache": language.value}
    text = json.dumps(noted, ensure_ascii=False)
    _path(folder, person).write_text(text, encoding="utf-8")


def what_it_does(folder: Path, actor: Actor) -> str:
    """Leer, wenn es niemand weiß oder sie seither eine andere Rolle bekam."""
    noted = _noted(folder, actor.id)
    does = noted.get("macht")
    return does if isinstance(does, str) and noted.get("rolle") == actor.role else ""


def spoken_with(folder: Path, person: str) -> Language:
    """In welcher Sprache das Büro mit ihr spricht. Vor ADR 0061 war es immer Deutsch."""
    said = _noted(folder, person).get("sprache")
    return next((each for each in Language if each.value == said), Language.GERMAN)


def _noted(folder: Path, person: str) -> dict[str, object]:
    try:
        raw: object = json.loads(_path(folder, person).read_bytes())
    except OSError, ValueError:
        return {}
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def _path(folder: Path, person: str) -> Path:
    return folder / f"{person}.rolle.json"
