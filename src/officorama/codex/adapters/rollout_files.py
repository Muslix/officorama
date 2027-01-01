"""Liest `~/.codex/sessions/JJJJ/MM/TT/rollout-*.jsonl`, ohne eine Datei je ganz zu laden.

Nur diesen Ordner: Daneben liegen die Anmeldung (`auth.json`) und anderes, das uns nichts angeht.
"""

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

from officorama.codex.adapters.rollout_rows import entries, tells_tokens
from officorama.codex.domain.entries import Entry, Skipped
from officorama.codex.ports.rollouts import Page, Round
from officorama.shared.places import OpenFile
from officorama.shared.tails import Lines, Tail, written_at

DAYS = 7
"""So viele Tage zurück suchen wir. Ein Auftrag liegt immer unter dem Tag, an dem er begann."""
AT_ONCE = 16
"""So viele neue Dateien lesen wir höchstens in einer Runde, die neuesten zuerst."""


class RolloutFiles:
    """Ruft immer derselbe Thread."""

    def __init__(self, sessions: Path, open_file: OpenFile) -> None:
        self._sessions = sessions
        self._open = open_file
        self._tails: dict[Path, Tail] = {}

    def read(self, now: datetime) -> Round:
        paths = self._relevant(now)
        self._tails = {path: tail for path, tail in self._tails.items() if path in paths}
        new = [path for path in paths if path not in self._tails][:AT_ONCE]
        self._tails |= {path: Tail() for path in new}
        pages: list[Page] = []
        unreadable = False
        for path, tail in tuple(self._tails.items()):
            try:
                found = tail.read(path, self._open, _tells_tokens)
            except FileNotFoundError:
                continue  # Codex räumt auf oder legt sie ins Archiv.
            except OSError:
                unreadable = True
                continue
            if found:
                pages.append(Page(str(path), _entries(found), found.afresh))
        return Round(frozenset(map(str, self._tails)), tuple(pages), unreadable)

    def _relevant(self, now: datetime) -> list[Path]:
        """Alles von heute und gestern, Älteres nur, wenn heute noch jemand hineinschrieb. Windows
        sagt bei einer offenen Datei nicht immer, wann das zuletzt war. Gibt es nichts davon, das
        Neueste: Darin steht das Limit."""
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        found: list[Path] = []
        newest: Path | None = None
        for age in range(DAYS + 1):
            files = sorted(self._of_day(now - timedelta(days=age)), reverse=True)
            newest = newest or next(iter(files), None)
            found += [path for path in files if age <= 1 or written_at(path) >= midnight]
        return found or [newest] if newest else []

    def _of_day(self, day: datetime) -> Iterator[Path]:
        return (self._sessions / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}").glob("rollout-*.jsonl")


def _entries(found: Lines) -> tuple[Entry, ...]:
    begin = [entry for line in found.begin for entry in entries(line)]
    skipped = [Skipped(entry.at) for entry in begin[-1:]]
    return (*begin, *skipped, *(entry for line in found.lines for entry in entries(line)))


def _tells_tokens(lines: list[bytes]) -> bool:
    return any(map(tells_tokens, lines))
