"""Liest den Anfang eines Protokolls, bis die Sitzung das erste Mal etwas tut."""

from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from officorama.shared.places import (
    LARGEST_BITE,
    OpenFile,
    Place,
    place_at,
    whole_lines,
)
from officorama.sitzungen.adapters.transcript_rows import steps
from officorama.sitzungen.domain.beginning import Beginner, Beginning

LONGEST = 2 * LARGEST_BITE
"""Weiter lesen wir nicht. Wer bis dahin nichts tat, liest wohl nur."""


@dataclass(slots=True)
class _Reading:
    place: Place = field(default_factory=lambda: Place(0, b"", torn=False))
    beginner: Beginner = field(default_factory=Beginner)


class TranscriptBeginnings:
    """Ruft immer derselbe Thread."""

    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file
        self._readings: dict[str, _Reading] = {}

    def of(self, session: str) -> Beginning | None:
        """`None`, solange Claude noch nicht geantwortet hat. Jeder Aufruf liest höchstens ein Stück
        weiter, und nach der ersten Arbeit keiner mehr."""
        reading = self._readings.setdefault(session, _Reading())
        if not reading.beginner.done and reading.place.offset < LONGEST:
            # Geht es nicht, dann beim nächsten Mal. Bis dahin gilt, was wir wissen.
            with suppress(OSError):
                self._read_on(session, reading)
        return reading.beginner.so_far()

    def _read_on(self, session: str, reading: _Reading) -> None:
        path = next(self._projects.glob(f"*/{session}.jsonl"), None)
        if path is None:
            return
        with self._open(path) as file:
            if not reading.place.is_in(file):  # Es ist eine andere Datei, also von vorn.
                reading.place, reading.beginner = place_at(file, 0), Beginner()
            file.seek(reading.place.offset)
            data = file.read(LARGEST_BITE)
        reading.place, lines = whole_lines(reading.place, data)
        for line in lines:
            for step in steps(line):
                reading.beginner.take(step)
