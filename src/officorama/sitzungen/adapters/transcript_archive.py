"""Liest alle Protokolle eines Projekts von vorn, Zeile für Zeile, für Auswertungen.

Dabei liegt nie mehr als eine Zeile im Speicher. Wer nur wissen will, was gerade geschieht, nimmt
`TranscriptFiles`.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from officorama.shared.places import OpenFile
from officorama.sitzungen.adapters.transcript_files import folder_name
from officorama.sitzungen.adapters.transcript_rows import entries
from officorama.sitzungen.domain.events import (
    QUESTION,
    Answered,
    Entry,
    ToolStarted,
    TurnEnded,
)

_WORKTREES = "--claude-worktrees-"
_BEGINNING = 64 * 1024
_FAILED = re.compile(rb'"is_error":\s*true')
_REACHES_ON = re.compile(
    rb'"name":\s*"(?:SendMessage|%s)"|"kind":\s*"peer"|"type":\s*"(?:ai|custom)-title"|%s'
    % (QUESTION.encode(), _FAILED.pattern)
)


@dataclass(frozen=True, slots=True)
class Transcript:
    """Das Protokoll einer Sitzung oder eines ihrer Helfer."""

    session: str
    helper: str | None
    path: Path
    written: datetime
    """Danach steht nichts mehr darin."""
    open_file: OpenFile

    def rows(self) -> Iterator[tuple[Entry, ...] | None]:
        """Je Zeile ihre Einträge; `None`, wenn wir sie nicht verstehen. Wirft `OSError`."""
        with self.open_file(self.path) as file:
            for line in file:
                if line.strip():
                    yield entries(line, self.helper)

    def failures(self) -> Iterator[tuple[Entry, ...] | None]:
        """Nur die Zeilen mit einer Fehlermeldung, dafür viel schneller."""
        with self.open_file(self.path) as file:
            for line in file:
                if _FAILED.search(line):
                    yield entries(line, self.helper)

    def reaching_on(self) -> Iterator[tuple[Entry, ...] | None]:
        """Nur, was über das Ende der Datei hinaus etwas bedeutet, dafür viel schneller: Nachrichten
        und ob sie scheiterten, Namen, und jede Rückfrage bis zu ihrer Antwort."""
        asking: str | None = None
        with self.open_file(self.path) as file:
            for line in file:
                if asking is None and not _REACHES_ON.search(line):
                    continue
                row = entries(line, self.helper)
                yield row
                asking = _still_asking(row or (), asking)

    def is_copy(self) -> bool:
        return is_copy(self.path, self.open_file)


def is_copy(path: Path, open_file: OpenFile) -> bool:
    """Eine Abzweigung beginnt mit den Zeilen der Sitzung, aus der sie stammt."""
    try:
        with open_file(path) as file:
            return b'"forkedFrom"' in file.read(_BEGINNING)
    except OSError:
        return False  # Dass die Datei nicht lesbar ist, zeigt sich beim Lesen.


def project_folders(projects: Path, project: str) -> list[Path]:
    """Die Protokollordner eines Projekts und seiner Worktrees. Windows unterscheidet nicht zwischen
    `e:` und `E:`, der Name des Ordners schon."""
    name = folder_name(project).casefold()
    return sorted(
        path
        for path in projects.glob("*")
        if (own := path.name.casefold()) == name or own.startswith(name + _WORKTREES)
    )


class TranscriptArchive:
    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file

    def transcripts(self, project: str) -> list[Transcript]:
        """Alle eines Projekts: zuerst die Sitzungen, dann Kopien, dann Helfer.

        Steht etwas in zwei Protokollen, zählt es so bei der Sitzung, in der es geschah.
        """
        found = [
            self._transcript(path.stem, None, path)
            for folder in project_folders(self._projects, project)
            for path in folder.glob("*.jsonl")
        ]
        found += [
            self._transcript(path.parts[-3], path.stem.removeprefix("agent-"), path)
            for folder in project_folders(self._projects, project)
            for path in folder.glob("*/subagents/agent-*.jsonl")
        ]
        return sorted(
            found,
            key=lambda each: (
                each.helper or "",
                each.helper is None and each.is_copy(),
                each.session,
            ),
        )

    def _transcript(self, session: str, helper: str | None, path: Path) -> Transcript:
        return Transcript(session, helper, path, _written(path), self._open)


def _written(path: Path) -> datetime:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except OSError:  # Eben umgezogen oder gelöscht. Dass etwas fehlt, zeigt sich beim Lesen.
        return datetime.fromtimestamp(0, UTC)


def _still_asking(row: tuple[Entry, ...], asking: str | None) -> str | None:
    """Zu welcher Antwort des Modells eine Rückfrage gehört, die noch offen sein kann. `None`, wenn
    keine; leer, solange nur `call-started` dasteht, das die Antwort nicht nennt."""
    for entry in row:
        match entry:
            case ToolStarted(tool=tool) if tool == QUESTION:
                asking = entry.answer or asking or ""
            case Answered() if asking and entry.answer != asking:
                asking = None
            case TurnEnded():
                asking = None
            case _:
                pass
    return asking
