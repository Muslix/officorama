"""Woher die Antworten kommen."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from officorama.sitzungen.domain.spending import Bite


class Transcript(Protocol):
    @property
    def key(self) -> str:
        """Eindeutig und immer gleich, auch wenn die Datei umzieht."""
        ...

    @property
    def session(self) -> str: ...

    @property
    def helper(self) -> str | None: ...

    @property
    def written(self) -> datetime: ...

    def is_copy(self) -> bool:
        """Eine Abzweigung beginnt mit den Zeilen einer anderen Sitzung."""
        ...

    def read(self, bookmark: str | None, since: datetime) -> Bite | None:
        """Das nächste Stück, ohne Lesezeichen ab etwa `since`; `None`, wenn es keines gibt. Wirft
        `OSError`."""
        ...


class Transcripts(Protocol):
    def files(self, project: str, sessions: Mapping[str, str]) -> Sequence[Transcript]:
        """Alle eines Projekts, dazu die der genannten Sitzungen (Kennung und Ordner)."""
        ...
