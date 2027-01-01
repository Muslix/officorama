"""Woher die Zahlen kommen: Protokolle, Sitzungsliste, Git und der eigene Verlauf."""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.shared.language import SpokenError
from officorama.sitzungen.domain.events import Entry
from officorama.sitzungen.domain.session import Session
from officorama.verlauf.domain.period import Period


class Transcript(Protocol):
    @property
    def session(self) -> str: ...

    @property
    def helper(self) -> str | None: ...

    @property
    def written(self) -> datetime:
        """Wann zuletzt etwas hineinkam. Alles darin ist älter."""
        ...

    def rows(self) -> Iterator[Sequence[Entry] | None]:
        """Je Zeile ihre Einträge; `None`, wenn wir sie nicht verstehen. Wirft `OSError`."""
        ...

    def reaching_on(self) -> Iterator[Sequence[Entry] | None]:
        """Nur, was über das Ende des Protokolls hinaus etwas bedeutet: Nachrichten, Namen und
        Rückfragen, jede bis zu ihrer Antwort."""
        ...

    def failures(self) -> Iterator[Sequence[Entry] | None]:
        """Nur die Zeilen mit einer Fehlermeldung."""
        ...


class Archive(Protocol):
    def transcripts(self, project: str) -> Sequence[Transcript]:
        """Alle, Kopien nach ihrem Original."""
        ...


class SessionList(Protocol):
    def sessions(self) -> Iterable[Session]:
        """Auch beendete: Hier geht es nur um ihre Namen."""
        ...


class RepositoryError(SpokenError):
    """Git antwortet nicht."""


@dataclass(frozen=True, slots=True)
class SharedFile:
    path: str
    branches: tuple[str, ...]


class Repository(Protocol):
    """Alles nur lesend. Wirft `RepositoryError`, auch wenn der Ordner kein Git hat."""

    def commits(self, period: Period) -> Mapping[str, int]:
        """Je Branch; ein Commit in mehreren zählt einmal, im Hauptbranch vor allen anderen."""
        ...

    def shared_files(self, at: datetime) -> Sequence[SharedFile]:
        """Was damals in mindestens zwei offenen Branches geändert war."""
        ...


@dataclass(frozen=True, slots=True)
class ProgramTime:
    person: str
    program: str
    seconds: float


@dataclass(frozen=True, slots=True)
class Watched:
    """Was das Büro selbst gemessen hat."""

    seconds: float
    """So lange lief es in dem Zeitraum."""
    programs: tuple[ProgramTime, ...] = ()


class Chronicle(Protocol):
    def watched(self, project: str, period: Period) -> Watched: ...
