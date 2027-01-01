"""Woher die Messwerte kommen."""

from typing import Protocol

from officorama.last.domain.processes import Snapshot
from officorama.sitzungen.domain.session import Session


class LoadSource(Protocol):
    def snapshot(self) -> Snapshot: ...


class SessionList(Protocol):
    def sessions(self) -> list[Session]:
        """Auch beendete: Ihre Einträge bleiben oft liegen."""
        ...
