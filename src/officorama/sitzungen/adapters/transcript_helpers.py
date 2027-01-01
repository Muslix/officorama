"""Liest `<Sitzung>/subagents/agent-*.jsonl` und was daneben in `agent-*.meta.json` steht."""

import json
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

from officorama.shared.places import OpenFile
from officorama.shared.tails import Lines, Tail, written_at
from officorama.sitzungen.adapters.transcript_files import folder_name
from officorama.sitzungen.adapters.transcript_rows import helper_entries
from officorama.sitzungen.domain.events import ToolStarted, TurnEnded
from officorama.sitzungen.domain.helper import About, HelperEntry
from officorama.sitzungen.ports.helpers import HelperPage, HelperRound

SEARCH_PAUSE = timedelta(seconds=30)
"""So lange warten wir, bevor wir den Ordner einer Sitzung wieder überall suchen."""
MOST = 50
"""So viele Helfer verfolgen wir je Sitzung, die zuletzt geschrieben haben."""
_LARGEST_ABOUT = 64 * 1024


class TranscriptHelpers:
    """Ruft immer derselbe Thread."""

    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file
        self._tails: dict[Path, Tail] = {}
        self._searched: dict[str, datetime] = {}
        self._homes: dict[str, Path] = {}

    def read(self, folders: Mapping[str, str], now: datetime) -> HelperRound:
        self._homes = {key: home for key, home in self._homes.items() if key in folders}
        self._searched = {key: at for key, at in self._searched.items() if key in folders}
        there = {
            path: session
            for session, folder in folders.items()
            if (home := self._home(session, folder, now))
            for path in _of_today(home, now)
        }
        self._tails = {path: self._tails.get(path) or Tail() for path in there}
        pages: list[HelperPage] = []
        unreadable = False
        for path, tail in self._tails.items():
            try:
                found = tail.read(path, self._open, lambda _: True)
            except FileNotFoundError:
                continue  # Zieht gerade um oder ist gelöscht.
            except OSError:
                unreadable = True
                continue
            if found:
                pages.append(
                    HelperPage(
                        file=str(path),
                        helper=path.stem.removeprefix("agent-"),
                        session=there[path],
                        about=self._about(path),
                        entries=_entries(found),
                        afresh=found.afresh,
                    )
                )
        return HelperRound(frozenset(map(str, self._tails)), tuple(pages), unreadable)

    def _home(self, session: str, folder: str, now: datetime) -> Path | None:
        """Wechselt eine Sitzung in einen Worktree, zieht auch dieser Ordner um."""
        expected = self._projects / folder_name(folder) / session / "subagents"
        for home in (expected, self._homes.get(session)):
            if home and home.is_dir():
                self._homes[session] = home
                return home
        searched = self._searched.get(session)
        if searched and now - searched < SEARCH_PAUSE:
            return None
        self._searched[session] = now
        found = next(self._projects.glob(f"*/{session}/subagents"), None)
        if found:
            self._homes[session] = found
        return found

    def _about(self, path: Path) -> About:
        """Ohne diese Datei, etwa bei einer älteren Version, bleibt der Auftrag selbst."""
        try:
            with self._open(path.with_suffix(".meta.json")) as file:
                row: object = json.loads(file.read(_LARGEST_ABOUT))
        except OSError, ValueError:
            return About()
        about = cast("dict[str, object]", row) if isinstance(row, dict) else {}
        kind, title = about.get("agentType"), about.get("description")
        return About(kind if isinstance(kind, str) else "", title if isinstance(title, str) else "")


def _entries(found: Lines) -> tuple[HelperEntry, ...]:
    """Wie ein Aufruf aus dem Anfang ausging, steht vielleicht im Stück, das fehlt. Und nach einem
    Ende kam noch etwas, also gilt es nicht mehr."""
    begin = (entry for line in found.begin for entry in helper_entries(line))
    return (
        *(entry for entry in begin if not isinstance(entry, ToolStarted | TurnEnded)),
        *(entry for line in found.lines for entry in helper_entries(line)),
    )


def _of_today(home: Path, now: datetime) -> list[Path]:
    """Wer heute schrieb, das Älteste zuerst."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    written = sorted((written_at(path), path) for path in home.glob("agent-*.jsonl"))
    return [path for at, path in written[-MOST:] if at >= midnight]
