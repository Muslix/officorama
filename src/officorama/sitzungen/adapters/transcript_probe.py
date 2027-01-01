"""Sieht sich das Ende eines Protokolls an: Verstehen wir die Zeilen, stehen die Tokens da?"""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import cast

from officorama.shared.places import OpenFile, before
from officorama.sitzungen.adapters.transcript_files import GLIMPSE
from officorama.sitzungen.adapters.transcript_rows import entries
from officorama.sitzungen.domain.events import (
    Answered,
    Ending,
    MessageReceived,
    ToolStarted,
    TurnEnded,
    UserWrote,
    Woken,
)
from officorama.sitzungen.domain.fit import Sample
from officorama.sitzungen.domain.session import Session
from officorama.sitzungen.ports.probe import Probe

_TOKENS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)
_MADE_UP = "<synthetic>"
_BEGINS = (Answered, MessageReceived, ToolStarted, UserWrote, Woken)
"""Danach läuft wieder ein Zug."""


class TranscriptProbe(Probe):
    """Ruft immer derselbe Thread."""

    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file
        self._seen: dict[str, tuple[Path, int, Sample]] = {}
        """Je Sitzung, wie groß ihr Protokoll beim letzten Mal war und was darin stand."""

    def sample(self, session: Session) -> Sample | None:
        try:
            return self._sample(session.id)
        except OSError:
            self._seen.pop(session.id, None)
            return None

    def _sample(self, session: str) -> Sample | None:
        seen = self._seen.get(session)
        path = seen[0] if seen else next(self._projects.glob(f"*/{session}.jsonl"), None)
        if path is None:
            return None
        size = path.stat().st_size
        if seen and seen[1] == size:
            return seen[2]
        with self._open(path) as file:
            data = before(file, size, GLIMPSE)
        lines = data.split(b"\n")[:-1]  # Die letzte schreibt Claude Code vielleicht gerade noch.
        found = _count(lines[1:] if size > GLIMPSE else lines)
        self._seen[session] = path, size, found
        return found


def _count(lines: Iterable[bytes]) -> Sample:
    rows = talk = understood = answers = 0
    missing: tuple[str, ...] = ()
    ended = None
    for line in lines:
        rows += 1
        row, found = _row(line), entries(line)
        if row.get("type") in ("assistant", "user"):
            talk, understood = talk + 1, understood + (found is not None)
            if (usage := _usage(row)) is not None:
                answers, missing = answers + 1, _missing(usage)
        for entry in found or ():
            if isinstance(entry, TurnEnded):
                ended = entry.at if entry.ending is Ending.DONE else None
            elif isinstance(entry, _BEGINS):
                ended = None
    return Sample(rows, talk, understood, answers, missing, ended)


def _row(line: bytes) -> dict[str, object]:
    try:
        row: object = json.loads(line)
    except ValueError, RecursionError:
        return {}
    return cast("dict[str, object]", row) if isinstance(row, dict) else {}


def _usage(row: dict[str, object]) -> dict[str, object] | None:
    """Leer, wenn die Antwort keine nennt; `None`, wenn es keine Antwort des Modells ist."""
    message = row.get("message")
    if row.get("type") != "assistant" or not isinstance(message, dict):
        return None
    answer = cast("dict[str, object]", message)
    if answer.get("model") == _MADE_UP:
        return None
    usage = answer.get("usage")
    return cast("dict[str, object]", usage) if isinstance(usage, dict) else {}


def _missing(usage: dict[str, object]) -> tuple[str, ...]:
    return tuple(name for name in _TOKENS if not isinstance(usage.get(name), int))
