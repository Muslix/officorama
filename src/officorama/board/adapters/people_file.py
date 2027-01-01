"""Wer am Board handelt, steht in `personen.json`. Die Datei schreibt nur das Büro.

Es trägt die Person ein, bevor ihre Sitzung startet. So stimmen Kennung, Name und Rolle auch, wenn
das Büro danach zu ist, und eine neue Rolle gilt beim nächsten Aufruf.
"""

from pathlib import Path
from typing import cast

from officorama.board.adapters.own_json import own_json
from officorama.board.domain.actors import Actor

PEOPLE = "personen.json"


def actor_from(folder: Path, person: str, unknown: str) -> Actor:
    """Kennt das Büro sie nicht mehr, heißt sie `unknown` und hat keine Rolle."""
    for entry in _people(folder / PEOPLE):
        if entry.get("id") == person:
            role = entry.get("chosen_role") or entry.get("found_role")
            role = None if _is_relieved(entry) else role
            return Actor(person, str(entry.get("name") or unknown), str(role) if role else None)
    return Actor(person, unknown)


def _is_relieved(entry: dict[str, object]) -> bool:
    """Ihre Rolle steht noch da, aber die hat jetzt die frische Sitzung (docs/adr/0035)."""
    relief = entry.get("relief")
    return isinstance(relief, dict) and bool(cast("dict[str, object]", relief).get("relieved"))


def _people(path: Path) -> list[dict[str, object]]:
    raw = own_json(path)
    entries = cast("list[object]", raw) if isinstance(raw, list) else []
    return [cast("dict[str, object]", each) for each in entries if isinstance(each, dict)]
