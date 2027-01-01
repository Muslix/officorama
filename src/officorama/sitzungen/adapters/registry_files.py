"""Liest `~/.claude/sessions/<pid>.json`.

Daneben liegen `*.key` mit den Schlüsseln, mit denen Sitzungen einander schreiben. Die liest dieses
Programm nie.
"""

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.session import Session, Status, name_without
from officorama.sitzungen.ports.registry import SessionRegistry

_LATEST_MS = 10**14
"""Im Jahr 5138. Eine größere Zahl meint etwas anderes als Millisekunden."""
_PLAIN = re.compile(r"[\w.-]{1,30}")


class RegistryFiles(SessionRegistry):
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._hint: Sentence | None = None
        self._unclear: dict[int, datetime | None] = {}

    def sessions(self) -> list[Session]:
        found = {path: _read(path) for path in sorted(self._folder.glob("*.json"))}
        sessions = [session for session in found.values() if session is not None]
        self._unclear = {
            int(path.stem): _changed(path)
            for path, session in found.items()
            if session is None and path.stem.isdecimal()
        }
        self._hint = None
        if found and not sessions:
            self._hint = sentence("source.sessions_not_understood")
        elif not found and not self._folder.is_dir():
            self._hint = sentence("source.sessions_missing")
        return sessions

    def hint(self) -> Sentence | None:
        return self._hint

    def unclear(self) -> Mapping[int, datetime | None]:
        return self._unclear


def _changed(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except OSError:
        return None


def _read(path: Path) -> Session | None:
    try:
        raw: object = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None  # Die Datei wird gerade geschrieben oder ist schon weg.
    if not isinstance(raw, dict):
        return None
    data = cast("dict[str, object]", raw)
    pid, identifier = data.get("pid"), data.get("sessionId")
    if not isinstance(pid, int) or not isinstance(identifier, str):
        return None
    started, address, updated, waiting_for = (
        data.get("procStart"),
        data.get("messagingSocketPath"),
        data.get("updatedAt"),
        data.get("waitingFor"),
    )
    version, status = data.get("version"), data.get("status")
    session = Session(
        id=identifier,
        pid=pid,
        started=int(started) if isinstance(started, str) and started.isdigit() else None,
        name=str(data.get("name") or name_without(identifier)),
        folder=str(data.get("cwd") or ""),
        status=_status(status),
        address=address if isinstance(address, str) else None,
        updated_ms=updated if isinstance(updated, int) and 0 < updated < _LATEST_MS else 0,
        waiting_for=waiting_for if isinstance(waiting_for, str) else "",
        version=version if isinstance(version, str) else None,
        strange_status="" if _status(status) in (None, status) else _in_short(status),
    )
    return replace(session, gaps=tuple(_gaps(session)))


def _gaps(session: Session) -> Iterator[str]:
    if not session.folder:
        yield "cwd"
    if session.started is None:
        yield "procStart"
    if not session.updated_ms:
        yield "updatedAt"


def _in_short(value: object) -> str:
    """Was dort steht, kommt auch in den Bericht. Darum nur, was wie ein Name aussieht."""
    return value if isinstance(value, str) and _PLAIN.fullmatch(value) else "?"


def _status(value: object) -> Status | None:
    """Einen Zustand, den wir nicht kennen, gibt es nur, weil gerade etwas geschieht."""
    if value is None:
        return None
    return Status(value) if isinstance(value, str) and value in set(Status) else Status.BUSY
