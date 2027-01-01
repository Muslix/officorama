"""Der Zugang einer Sitzung zum Board: je Person eine Datei für `claude --mcp-config` und ein Befehl
für den Einstieg.

Darin steht fest, für welches Büro und als wer sie handelt. Beides kommt so von außen und ist keine
Angabe, die ein Werkzeug annimmt.
"""

import contextlib
import json
import time
from pathlib import Path

from officorama.board.adapters import mcp_server
from officorama.board.adapters.role_file import note_role
from officorama.board.domain.access import SERVER
from officorama.shared.language import Language

FOLDER = "board"
KEPT = 30 * 24 * 60 * 60
"""Sekunden. Gelesen wird die Datei nur, wenn eine Sitzung startet."""

ENTRY = (
    "import os, runpy, sys; s = sys.argv.pop(1); sys.path.insert(0, s); "
    "os.path.isfile(os.path.join(s, 'officorama', 'board', 'adapters', 'entry_call.py')) and "
    "runpy.run_module('officorama.board.adapters.entry_call', run_name='__main__')"
)
"""Fehlt das Programm, weil es jemand verschoben hat, geschieht nichts. Eine Sitzung kennt diesen
Befehl, solange sie läuft: `entry_call` und seine Angaben bleiben, wie sie sind."""


class AccessFiles:
    def __init__(self, own: Path, python: str) -> None:
        self._own = own
        self._python = python

    def write(
        self,
        office: str,
        person: str,
        role: str = "",
        does: str = "",
        language: Language = Language.GERMAN,
    ) -> Path:
        """`does`: was ihre Rolle macht, für den Einstieg. `language`: in ihr liest sie ihn.
        Wirft `OSError`, wenn es nicht geht."""
        folder = self._own / FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        self._tidy(folder)
        server = {
            "type": "stdio",
            "command": self._python,
            # Ohne `site` startet es schneller. `-I`: Kein Modul aus dem Projekt drängt sich vor.
            "args": ["-I", "-S", mcp_server.__file__, str(self._own), office, person],
            # Sonst müsste sie die Werkzeuge erst suchen, bevor sie nach ihrer Aufgabe fragt.
            "alwaysLoad": True,
        }
        path = folder / f"{person}.json"
        path.write_text(
            json.dumps({"mcpServers": {SERVER: server}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        note_role(folder, person, role, does, language)
        return path

    def entry(self, office: str, person: str) -> tuple[str, ...]:
        """Gibt den Einstieg aus, für einen Hook."""
        sources, own = mcp_server.SOURCES, str(self._own)
        return (self._python, "-I", "-S", "-c", ENTRY, sources, own, office, person)

    def _tidy(self, folder: Path) -> None:
        for path in folder.glob("*.json"):
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > KEPT:
                    path.unlink()
