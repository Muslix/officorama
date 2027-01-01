"""Liest aus den Protokollen eines Projekts, was Antworten verbraucht haben, Stück für Stück.

Ein Lesezeichen sagt, wie weit wir waren. Ohne eines suchen wir die Stelle, an der die gefragte
Zeit beginnt: Protokolle werden bis zu 700 MB groß, und meist zählen nur die letzten Tage.
"""

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from officorama.shared.places import (
    LARGEST_BITE,
    OpenFile,
    Place,
    place_at,
    whole_lines,
)
from officorama.sitzungen.adapters.transcript_archive import is_copy, project_folders
from officorama.sitzungen.adapters.transcript_files import folder_name
from officorama.sitzungen.adapters.transcript_rows import entries
from officorama.sitzungen.domain.spending import Bite

# Alles andere ist hier ohne Belang, und ein Blick auf die Art spart fast die ganze Arbeit.
_COUNTS = re.compile(rb'"type":\s*"assistant"|"compact_boundary"')
_TIME = re.compile(rb'"timestamp":\s*"([^"]{10,40})"')
CLOSE_ENOUGH = 1024 * 1024
"""So genau suchen wir den Einstieg. Was davor steht, wird mitgelesen und zählt nicht."""


@dataclass(frozen=True, slots=True)
class SpendingFile:
    """Das Protokoll einer Sitzung oder eines ihrer Helfer."""

    session: str
    helper: str | None
    path: Path
    size: int
    written: datetime
    open_file: OpenFile

    @property
    def key(self) -> str:
        """Bleibt gleich, wenn die Datei in den Ordner eines Worktrees umzieht."""
        return f"{self.session}/{self.helper}" if self.helper else self.session

    def is_copy(self) -> bool:
        return is_copy(self.path, self.open_file)

    def read(self, bookmark: str | None, since: datetime) -> Bite | None:
        """Das nächste Stück; `None`, wenn seit dem Lesezeichen nichts dazukam. Wirft `OSError`."""
        known = _place(bookmark) if bookmark else None
        if known and known.offset == self.size:
            return None
        with self.open_file(self.path) as file:
            place = known if known and known.is_in(file) else _entrance(file, self.size, since)
            file.seek(place.offset)
            data = file.read(LARGEST_BITE)
        after, lines = whole_lines(place, data)
        rows = [entries(line, self.helper) or () for line in lines if _COUNTS.search(line)]
        more = len(data) == LARGEST_BITE
        return Bite(rows, _bookmark(after), len(data), more, beginning=place.offset == 0)


class TranscriptSpending:
    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file

    def files(self, project: str, sessions: Mapping[str, str]) -> list[SpendingFile]:
        """Alle Protokolle eines Projekts und seiner Worktrees.

        Dazu die der `sessions` (Kennung und Ordner), von denen wir wissen, dass sie dazugehören:
        Arbeitet eine in einem anderen Unterordner, sieht man es dem Namen des Protokollordners
        nicht an.
        """
        known = {
            self._projects / folder_name(folder) / f"{session}.jsonl"
            for session, folder in sessions.items()
        }
        found = dict[str, SpendingFile]()
        for path, helper in self._paths(project_folders(self._projects, project), known):
            session = path.parts[-3] if helper else path.stem
            try:
                status = path.stat()
            except OSError:
                continue  # Eine geratene Stelle, oder die Datei zieht gerade um.
            written = datetime.fromtimestamp(status.st_mtime, UTC)
            file = SpendingFile(session, helper, path, status.st_size, written, self._open)
            found[file.key] = file
        return list(found.values())

    def _paths(
        self, folders: Iterable[Path], known: Iterable[Path]
    ) -> Iterator[tuple[Path, str | None]]:
        for path in sorted({*known, *(path for each in folders for path in each.glob("*.jsonl"))}):
            yield path, None
        homes = [path.with_suffix("") for path in known]
        helpers = {path for each in folders for path in each.glob("*/subagents/agent-*.jsonl")}
        helpers |= {path for home in homes for path in home.glob("subagents/agent-*.jsonl")}
        for path in sorted(helpers):
            yield path, path.stem.removeprefix("agent-")


def _bookmark(place: Place) -> str:
    return f"{place.offset}:{int(place.torn)}:{place.anchor.hex()}"


def _place(bookmark: str) -> Place:
    offset, torn, anchor = bookmark.split(":")
    return Place(int(offset), bytes.fromhex(anchor), torn == "1")


def _entrance(file: BinaryIO, size: int, since: datetime) -> Place:
    """Eine Stelle kurz vor `since`. Die Zeilen stehen in der Reihenfolge ihrer Zeit."""
    early, late = 0, size
    while late - early > CLOSE_ENOUGH:
        middle = (early + late) // 2
        at = _time_behind(file, middle, late)
        if at is not None and at < since:
            early = middle
        else:
            late = middle
    return place_at(file, early)


def _time_behind(file: BinaryIO, offset: int, until: int) -> datetime | None:
    file.seek(offset)
    file.readline()  # Der Rest einer Zeile, deren Anfang wir nicht haben.
    while file.tell() < until and (line := file.readline()):
        # Stehen mehrere darin, gilt die späteste: Lieber zu früh einsteigen als zu spät.
        if times := [time for text in _TIME.findall(line) if (time := _time(text))]:
            return max(times)
    return None


def _time(text: bytes) -> datetime | None:
    try:
        time = datetime.fromisoformat(text.decode())
    except ValueError:
        return None
    return time if time.tzinfo else None
