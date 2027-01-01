"""Liest `~/.claude/projects/<Ordner>/<Sitzung>.jsonl`, ohne eine Datei je ganz zu laden.

Protokolle werden bis zu 700 MB groß. Je Datei merken wir uns die Stelle hinter der letzten ganzen
Zeile und lesen beim nächsten Mal ab dort. Meldungen von Windows über geänderte Dateien sind
unzuverlässig, deshalb fragt jede Runde nach der Größe; das kostet Mikrosekunden.

Die Dateien gehören Claude Code. Sie sind nur so lange offen, wie ein Lesen dauert, und
`open_file` muss sie so öffnen, dass Claude Code sie dabei beschreiben und umbenennen kann.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from officorama.shared.places import (
    LARGEST_BITE,
    OpenFile,
    Place,
    before,
    place_at,
    whole_lines,
)
from officorama.sitzungen.adapters.transcript_rows import entries
from officorama.sitzungen.domain.events import Entry
from officorama.sitzungen.domain.session import Session
from officorama.sitzungen.ports.transcripts import Beginning, Page, UnreadableError

OPENING = 1024 * 1024
"""So viel lesen wir vom Anfang einer Datei, die auf einmal zu groß ist."""
GLIMPSE = 256 * 1024
"""So viel vom Ende genügt meist, um zu sehen, wann jemand zuletzt schrieb."""
SEARCH_PAUSE = timedelta(seconds=5)
"""So lange warten wir, bevor wir ein fehlendes Protokoll wieder in allen Ordnern suchen."""
HELPER_DONE = timedelta(minutes=10)
"""Schreibt ein Helfer so lange nichts, war er beim Einstieg schon fertig."""

type _Rows = list[tuple[Entry, ...] | None]


@dataclass(frozen=True, slots=True)
class _Found:
    beginning: Beginning
    lines: list[bytes]
    opening: list[bytes] | None
    """Die ersten Zeilen, falls `lines` erst weiter hinten beginnt."""
    last: _Rows | None
    """Die letzten Zeilen, falls wir vom Vorhandenen nichts lesen."""


class _Tail:
    """Das Ende einer Datei, an dem immer Neues dazukommt."""

    def __init__(self, helper: str | None = None, history: int = LARGEST_BITE) -> None:
        self._helper = helper
        self._history = history
        """So viel vom Vorhandenen lesen wir beim Einstieg."""
        self._place: Place | None = None
        self._size: int | None = None
        """So groß war die Datei, als wir alles gelesen hatten."""

    def read(self, path: Path, open_file: OpenFile) -> _Found | None:
        """Die neuen ganzen Zeilen; `None`, wenn nichts dazukam."""
        size = path.stat().st_size
        if size == self._size:
            return None
        with open_file(path) as file:
            beginning, place = self._locate(file, size)
            file.seek(place.offset)
            data = file.read(min(LARGEST_BITE, max(0, size - place.offset)))
            missed = place.offset if beginning is not Beginning.CONTINUED else 0
            opening = last = None
            if missed and self._history:
                opening = before(file, min(OPENING, missed), OPENING).split(b"\n")[:-1]
            elif missed:
                last = _last_rows(file, missed, self._helper)
        # Erst jetzt merken: Schlägt das Lesen fehl, versucht es die nächste Runde noch einmal.
        self._size = size if place.offset + len(data) >= size else None
        self._place, lines = whole_lines(place, data)
        return _Found(beginning, lines, opening, last)

    def _locate(self, file: BinaryIO, size: int) -> tuple[Beginning, Place]:
        """Die gemerkte Stelle, wenn es noch dieselbe Datei ist, sonst der Einstieg am Ende."""
        known = self._place
        if known and known.is_in(file):
            return Beginning.CONTINUED, known
        place = place_at(file, max(0, size - self._history))
        return Beginning.AGAIN if known else Beginning.FIRST, place


class _SessionFiles:
    def __init__(self) -> None:
        self.path: Path | None = None
        self.searched: datetime | None = None
        self.own = _Tail()
        self.helpers: dict[str, _Tail] = {}


class TranscriptFiles:
    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file
        self._sessions: dict[str, _SessionFiles] = {}

    def news(self, session: Session, now: datetime) -> Iterator[Page]:
        files = self._sessions.setdefault(session.id, _SessionFiles())
        path = self._find(session, files, now)
        if path is None:
            return  # Vor der ersten Eingabe gibt es noch kein Protokoll.
        yield from self._page(path, files.own, None)
        for file in sorted(path.with_suffix("").glob("subagents/agent-*.jsonl")):
            helper = file.stem.removeprefix("agent-")
            if helper not in files.helpers:
                files.helpers[helper] = _Tail(helper, history(file, now))
            yield from self._page(file, files.helpers[helper], helper)

    def _page(self, path: Path, tail: _Tail, helper: str | None) -> Iterator[Page]:
        try:
            found = tail.read(path, self._open)
        except FileNotFoundError:
            return  # Zieht gerade um oder ist gelöscht.
        except OSError as error:
            raise UnreadableError(type(error).__name__) from error
        if found:
            yield Page(helper, found.beginning, _rows(found.lines, helper))
            if found.opening is not None and helper is None:
                yield Page(helper, Beginning.OPENING, _rows(found.opening, helper))
            if found.last is not None:
                yield Page(helper, Beginning.LAST, found.last)

    def _find(self, session: Session, files: _SessionFiles, now: datetime) -> Path | None:
        """Wechselt eine Sitzung in einen Worktree, zieht ihr Protokoll in dessen Ordner um."""
        expected = self._projects / folder_name(session.folder) / f"{session.id}.jsonl"
        for path in (expected, files.path):
            if path and path.is_file():
                files.path = path
                return path
        if files.searched is None or now - files.searched >= SEARCH_PAUSE:
            files.searched = now
            files.path = next(self._projects.glob(f"*/{session.id}.jsonl"), None)
            return files.path
        return None


def _rows(lines: list[bytes], helper: str | None) -> _Rows:
    return [entries(line, helper) for line in lines if line.strip()]


def _last_rows(file: BinaryIO, end: int, helper: str | None) -> _Rows:
    """Erst ein kleines Stück. Mehr nur, wenn darin nichts steht, was wir verstehen."""
    rows = _rows(before(file, end, GLIMPSE).split(b"\n"), helper)
    if any(rows) or end <= GLIMPSE:
        return rows
    return _rows(before(file, end, LARGEST_BITE).split(b"\n"), helper)


def history(helper: Path, now: datetime) -> int:
    """Von einem Helfer, der längst fertig ist, zählt nur, was noch dazukommt."""
    try:
        quiet = now.timestamp() - helper.stat().st_mtime
    except OSError:
        return LARGEST_BITE
    return 0 if quiet > HELPER_DONE.total_seconds() else LARGEST_BITE


def folder_name(folder: str) -> str:
    """Der Ordner eines Projekts unter `~/.claude/projects`, so wie Claude Code ihn nennt."""
    return re.sub(r"[^A-Za-z0-9-]", "-", folder)
