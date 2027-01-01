"""Sieht nach, welche Plugins, MCP-Server und Skills Claude Code hier laden würde. Liest nur, und
aus `~/.claude.json` nur die Namen der Server: Daneben stehen Zugänge.

Wo was steht: <https://code.claude.com/docs/en/settings>, nachgelesen am 29.12.2026.
"""

import json
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path, PureWindowsPath
from typing import BinaryIO, cast

from officorama.steuerung.domain.slim import Extra, Kind, Stock

type Json = Mapping[str, object]

_LARGEST = 32 * 1024 * 1024
"""So groß ist keine dieser Dateien."""


class ClaudeShelf:
    def __init__(
        self, home: Path, open_file: Callable[[Path], BinaryIO], moved: str | None = None
    ) -> None:
        """`home` ist der Ordner des Nutzers. `moved` ist `CLAUDE_CONFIG_DIR`: Dort liegt dann alles
        aus `~/.claude` und auch `.claude.json`."""
        self._own = Path(moved) if moved else home / ".claude"
        self._register = (Path(moved) if moved else home) / ".claude.json"
        self._open = open_file

    def look(self, folder: str) -> Stock:
        """Für eine Sitzung in diesem Ordner. Wirft nie: Daran darf kein Start scheitern."""
        # Wie Claude Code auch in den Ordnern darüber: Ein Worktree liegt im Projekt.
        places = [Path(folder), *Path(folder).parents]
        unreadable: list[str] = []
        found = {
            *self._plugins(places, unreadable),
            *self._servers(places, unreadable),
            *self._skills(places),
        }
        return Stock(frozenset(found), tuple(dict.fromkeys(unreadable)))

    def _plugins(self, places: list[Path], unreadable: list[str]) -> Iterator[Extra]:
        names = dict[str, bool]()
        for path in self._own.glob("plugins/synced/*/*/.claude-plugin/plugin.json"):
            if name := self._read(path, unreadable).get("name"):
                names[f"{name}@synced"] = True
        # Das Genauere zuletzt: Es gilt vor dem Allgemeinen.
        files = [self._own / "settings.json"]
        for place in reversed(places):
            files += [place / ".claude" / name for name in ("settings.json", "settings.local.json")]
        for path in files:
            for name, on in _part(self._read(path, unreadable), "enabledPlugins").items():
                names[name] = on is not False
        return (Extra(Kind.PLUGIN, name) for name, on in names.items() if on)

    def _servers(self, places: list[Path], unreadable: list[str]) -> Iterator[Extra]:
        own = self._read(self._register, unreadable)
        # `e:/Spiel` und `E:\Spiel` sind derselbe Ordner.
        here = {PureWindowsPath(place) for place in places}
        rows = [own]
        for folder, project in _part(own, "projects").items():
            if PureWindowsPath(folder) in here and isinstance(project, dict):
                rows.append(cast("Json", project))
        rows += [self._read(place / ".mcp.json", unreadable) for place in places]
        return (Extra(Kind.SERVER, name) for row in rows for name in _part(row, "mcpServers"))

    def _skills(self, places: list[Path]) -> Iterator[Extra]:
        for own in (self._own, *(place / ".claude" for place in places)):
            for pattern in ("*/SKILL.md", "synced/*/*/SKILL.md"):
                for path in (own / "skills").glob(pattern):
                    yield Extra(Kind.SKILL, path.parent.name)

    def _read(self, path: Path, unreadable: list[str]) -> Json:
        try:
            with self._open(path) as file:
                content: object = json.loads(file.read(_LARGEST).decode("utf-8-sig"))
        except FileNotFoundError, NotADirectoryError:
            return {}
        except OSError, ValueError, RecursionError:
            unreadable.append(path.name)
            return {}
        return cast("Json", content) if isinstance(content, dict) else {}


def _part(row: Json, key: str) -> Json:
    value = row.get(key)
    return cast("Json", value) if isinstance(value, dict) else {}
