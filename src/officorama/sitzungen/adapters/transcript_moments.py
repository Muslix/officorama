"""Schlägt in einem Protokoll eine Uhrzeit nach, ohne es ganz zu lesen.

An ein Protokoll wird nur angehängt, seine Zeilen stehen also nach der Zeit geordnet. Darum genügt
Halbieren: Bei 700 MB sind es etwa 14 Blicke, dann ein Stück am Ort.
"""

from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from officorama.shared.places import OpenFile
from officorama.sitzungen.adapters.transcript_rows import entries, moment_of
from officorama.sitzungen.domain.events import Entry

NEAR = 64 * 1024
"""Ab hier lohnt sich Halbieren nicht mehr, wir lesen einfach weiter."""
MOST = 32 * 1024 * 1024
"""So viele Bytes lesen wir höchstens. Nur wer in Zeilen voller Bilder sucht, kommt in die Nähe."""


class TranscriptMoments:
    """Aus jedem Thread."""

    def __init__(self, projects: Path, open_file: OpenFile, most: int = MOST) -> None:
        self._projects = projects
        self._open = open_file
        self._most = most

    def between(self, session: str, begin: datetime, end: datetime) -> Iterator[Sequence[Entry]]:
        path = next(self._projects.glob(f"*/{session}.jsonl"), None)
        if path is None:
            return
        size = path.stat().st_size
        with self._open(path) as file:
            lines = _Lines(file, self._most)
            lines.go_to(_shortly_before(lines, size, begin))
            for line in lines:
                at = moment_of(line)
                if at and at > end:
                    return
                if at and at >= begin and (found := entries(line)):
                    yield found


class _Lines:
    """Zeilen ab einer Stelle, bis die erlaubte Menge gelesen ist."""

    def __init__(self, file: BinaryIO, most: int) -> None:
        self._file = file
        self._left = most
        self.offset = 0
        """Hier beginnt die nächste Zeile."""

    def go_to(self, offset: int) -> None:
        self._file.seek(offset)
        self.offset = offset

    def __iter__(self) -> Iterator[bytes]:
        while line := self._file.readline(self._left):
            self._left -= len(line)
            self.offset += len(line)
            yield line


def _shortly_before(lines: _Lines, size: int, begin: datetime) -> int:
    """Eine Stelle, vor der nichts steht, was `begin` oder später geschah."""
    low, high = 0, size
    while high - low > NEAR:
        middle = (low + high) // 2
        early = _early_line(lines, middle, high, begin)
        if early is None:
            high = middle
        else:
            low = early
    return low


def _early_line(lines: _Lines, middle: int, high: int, begin: datetime) -> int | None:
    """Wo die erste Zeile mit einer Zeit zwischen `middle` und `high` endet, falls sie vor `begin`
    geschah."""
    lines.go_to(middle)
    whole = iter(lines)
    next(whole, None)  # Die erste ist meist angeschnitten.
    while lines.offset < high and (line := next(whole, None)):
        if at := moment_of(line):
            return lines.offset if at < begin else None
    return None
