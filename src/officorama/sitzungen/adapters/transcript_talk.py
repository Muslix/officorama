"""Liest Stücke eines Protokolls für das Gespräch, nie die ganze Datei und nur auf Nachfrage."""

from collections.abc import Iterator, Sequence
from pathlib import Path

from officorama.shared.places import LARGEST_BITE, OpenFile, before
from officorama.sitzungen.adapters.transcript_rows import entries
from officorama.sitzungen.domain.events import Entry
from officorama.sitzungen.ports.talk import Stretch

BITE = 512 * 1024
"""So viel lesen wir auf einmal. Passt keine ganze Zeile hinein, holen wir nach, was davor steht."""


class TranscriptTalk:
    """Aus jedem Thread."""

    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file
        self._paths: dict[str, Path] = {}

    def size(self, session: str) -> int | None:
        path = self._find(session)
        return path.stat().st_size if path else None

    def before(self, session: str, end: int, most: int) -> Stretch | None:
        path = self._find(session)
        if path is None:
            return Stretch(0, 0)
        with self._open(path) as file:
            data, begin, length = b"", end, min(BITE, most)
            while True:
                above = max(0, end - length)
                data, begin = before(file, begin, begin - above) + data, above
                # Die erste Zeile ist meist angeschnitten. Sie kommt mit dem nächsten Stück.
                first = data.find(b"\n") + 1 if begin else 0
                last = data.rfind(b"\n") + 1
                if not begin or first < last:
                    lines = tuple(_lines(data[first:last], begin + first))
                    return Stretch(begin + first, begin + last, lines, len(data))
                if length == most:
                    return None
                length = min(most, length * 2)

    def after(self, session: str, begin: int) -> Stretch | None:
        path = self._find(session)
        if path is None:  # Vor der ersten Eingabe gibt es noch keines.
            return None if begin else Stretch(0, 0)
        with self._open(path) as file:
            if begin and before(file, begin, 1) != b"\n":
                return None  # Die Datei ist kürzer als damals oder eine andere.
            file.seek(begin)
            data = file.read(LARGEST_BITE)
        last = data.rfind(b"\n") + 1
        if len(data) == LARGEST_BITE:
            last = last or len(data)
        return Stretch(begin, begin + last, tuple(_lines(data[:last], begin)))

    def _find(self, session: str) -> Path | None:
        """Wechselt eine Sitzung in einen Worktree, zieht ihr Protokoll in dessen Ordner um."""
        known = self._paths.get(session)
        if known is None or not known.is_file():
            known = next(self._projects.glob(f"*/{session}.jsonl"), None)
            if known:
                self._paths[session] = known
        return known


def _lines(data: bytes, begin: int) -> Iterator[tuple[int, Sequence[Entry]]]:
    for line in data.split(b"\n"):
        if found := entries(line):
            yield begin, found
        begin += len(line) + 1
