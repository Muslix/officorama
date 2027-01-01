"""Dreht sich eine Sitzung im Kreis? Ihre Werkzeuge scheitern immer wieder (docs/spec.md, 11)."""

from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.sitzungen.domain.events import ToolFinished

IN_A_ROW = 5
"""So oft nacheinander scheitert dasselbe Werkzeug, ohne einen anderen Aufruf dazwischen: Fünf rote
Tests, zwischen denen sie liest und ändert, sind gewöhnliche Arbeit."""
RECENT = 12
FAILED_OF_RECENT = 6
CALM = 3
"""Gelingen so viele Aufrufe am Stück, ist sie heraus."""
_DRAGGED_ALONG = ("Sibling tool call errored", "Cancelled: parallel tool call")
"""So endet, was nur mit abbrach, weil ein Aufruf daneben scheiterte. Das ist kein Versuch."""


@dataclass(frozen=True, slots=True)
class Loop:
    since: datetime
    """Seit diesem Fehlschlag. Solange es derselbe Kreis ist, bleibt die Zeit gleich."""
    tool: str
    """Was zuletzt scheiterte."""
    failed: int
    of: int | None
    """Von so vielen Aufrufen; `None`, wenn `failed` nacheinander scheiterten."""
    error: str


class Attempts:
    """Nur die eigenen Aufrufe einer Sitzung: Ihre Helfer versuchen etwas anderes."""

    def __init__(self) -> None:
        self._recent: deque[bool] = deque(maxlen=RECENT)
        self._in_a_row = 0
        self._tool = ""
        """Welches Werkzeug so oft nacheinander gescheitert ist."""
        self._calm = 0
        self.loop: Loop | None = None

    def add(self, tool: str, result: ToolFinished) -> None:
        if result.cancelled or any(mark in result.error for mark in _DRAGGED_ALONG):
            return
        self._recent.append(result.failed)
        if result.failed:
            self._calm = 0
            self._in_a_row = self._in_a_row + 1 if tool == self._tool else 1
            self._tool = tool
            self.loop = self._found(tool, result)
            return
        self._in_a_row = 0
        self._calm += 1
        if self.loop and self._calm >= CALM:
            self.start_over()

    def start_over(self) -> None:
        self._recent.clear()
        self._in_a_row = 0
        self._calm = 0
        self.loop = None

    def _found(self, tool: str, result: ToolFinished) -> Loop | None:
        since = self.loop.since if self.loop else result.at
        if self._in_a_row >= IN_A_ROW:
            return Loop(since, tool, self._in_a_row, None, result.error)
        failed = sum(self._recent)
        if failed >= FAILED_OF_RECENT:
            return Loop(since, tool, failed, len(self._recent), result.error)
        # Noch derselbe Kreis, auch wenn gerade weniger scheitert.
        return self.loop and replace(self.loop, error=result.error, tool=tool)
