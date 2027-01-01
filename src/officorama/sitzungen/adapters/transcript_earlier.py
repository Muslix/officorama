"""Findet die letzten Sitzungen eines Projekts, um sie fortzusetzen.

Gelesen wird je Protokoll nur der Anfang, bis die ersten Nachrichten des Nutzers da sind, und ein
Stück vom Ende: Dorthin schreibt Claude Code Namen, Titel und Ordner immer wieder.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from officorama.shared.places import OpenFile
from officorama.sitzungen.adapters.transcript_archive import project_folders
from officorama.sitzungen.adapters.transcript_files import OPENING
from officorama.sitzungen.adapters.transcript_places import folders_in
from officorama.sitzungen.adapters.transcript_rows import entries
from officorama.sitzungen.application.following import FIRST_MESSAGES, FIRST_WORDS
from officorama.sitzungen.domain.earlier import EarlierSession
from officorama.sitzungen.domain.events import Spent, Titled, UserWrote

ENDING = 256 * 1024
MOST = 40
"""So viele Protokolle sehen wir höchstens an. Ältere setzt niemand mehr fort."""
_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]*")
"""Sie wird ein Teil des Befehls, also nichts, was dort etwas anderes hieße."""
_TALK = re.compile(rb'"type":\s*"user"')
_ANSWER = re.compile(rb'"type":\s*"assistant"')
_TITLE = re.compile(rb'"type":\s*"(?:ai|custom)-title"')

type _Key = tuple[Path, float, int]


class TranscriptEarlier:
    """Aus jedem Thread."""

    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file
        self._lock = Lock()
        self._read: dict[_Key, EarlierSession | None] = {}
        """Was sich nicht geändert hat, lesen wir nicht noch einmal."""

    def of(self, project: str) -> Iterator[EarlierSession]:
        """Alle eines Projekts und seiner Worktrees, auch laufende, die neueste zuerst.

        Liest Protokoll für Protokoll: Wer genug hat, hört auf.
        """
        keys = [
            key
            for folder in project_folders(self._projects, project)
            for path in folder.glob("*.jsonl")
            if _ID.fullmatch(path.stem) and (key := _key(path))
        ]
        keys.sort(key=lambda key: key[1], reverse=True)
        for key in keys[:MOST]:
            with self._lock:
                if key not in self._read:
                    self._read[key] = self._session(key)
                session = self._read[key]
            if session:
                yield session

    def _session(self, key: _Key) -> EarlierSession | None:
        path, written, size = key
        try:
            with self._open(path) as file:
                beginning = file.read(OPENING)
                file.seek(max(len(beginning), size - ENDING))
                ending = file.read(ENDING)
        except OSError:
            return None  # Wird gerade gelöscht, oder ihr Worktree zieht um.
        data = beginning + b"\n" + ending
        folders = list(folders_in(data, path.parent.name))
        if not (folders and _TALK.search(beginning)):
            return None  # Ohne Gespräch hat Claude Code nichts fortzusetzen.
        titles = {
            entry.chosen: entry.title
            for line in data.split(b"\n")
            if _TITLE.search(line)
            for entry in entries(line) or ()
            if isinstance(entry, Titled)
        }
        return EarlierSession(
            id=path.stem,
            folder=folders[-1],
            last=datetime.fromtimestamp(written, UTC).astimezone(),
            name=titles.get(True, ""),
            title=titles.get(False, ""),
            opening=_first_messages(beginning.split(b"\n")),
            model=_last_model(data.split(b"\n")),
        )


def _key(path: Path) -> _Key | None:
    try:
        about = path.stat()
    except OSError:
        return None
    return path, about.st_mtime, about.st_size


def _last_model(lines: Sequence[bytes]) -> str:
    found = (
        entry.model
        for line in reversed(lines)
        if _ANSWER.search(line)
        for entry in entries(line) or ()
        if isinstance(entry, Spent) and entry.helper is None and entry.model
    )
    return next(found, "")


def _first_messages(lines: Iterable[bytes]) -> tuple[str, ...]:
    found: list[str] = []
    for line in lines:
        found += [e.text[:FIRST_WORDS] for e in entries(line) or () if isinstance(e, UserWrote)]
        if len(found) >= FIRST_MESSAGES:
            break
    return tuple(found[:FIRST_MESSAGES])
