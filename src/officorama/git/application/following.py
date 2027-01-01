"""Verfolgt das Git eines Projekts. Antwortet es nicht, gilt, was zuletzt bekannt war."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime

from officorama.git.domain.branches import CommitContent, FileChange, Overview
from officorama.git.domain.drift import Arrival, Drift
from officorama.git.domain.reach import Tip, Whereabouts
from officorama.git.domain.repository import Repository
from officorama.git.ports.project import Project, UnreadableError
from officorama.shared.language import Sentence


@dataclass(frozen=True, slots=True)
class Look:
    known: bool
    """Ob Git überhaupt schon einmal geantwortet hat."""
    repository: Repository | None
    """`None`, wenn der Ordner kein Git hat. Das ist ganz normal."""
    trouble: str | Sentence | None = None
    """Warum die Angabe alt ist oder fehlt."""


class RepositoryFollower:
    def __init__(self, project: Project) -> None:
        self._project = project
        self._last = Look(known=False, repository=None)

    def look(self, since: datetime) -> Look:
        try:
            self._last = Look(known=True, repository=self._project.read(since))
        except UnreadableError as error:
            return Look(self._last.known, self._last.repository, error.why)
        return self._last

    def overview(self, count: int) -> Overview:
        """Für die Git-Ansicht: frisch gelesen, nie der alte Stand. Ab hier werfen
        alle `RepositoryError`."""
        return self._project.overview(count)

    def content(self, commit: str) -> CommitContent:
        return self._project.content(commit)

    def change(self, commit: str, path: str) -> FileChange:
        return self._project.change(commit, path)

    def picture(self, commit: str, path: str) -> bytes:
        return self._project.picture(commit, path)

    def drift(self, branches: Collection[str]) -> Drift | None:
        return self._project.drift(branches)

    def arrivals(self, branch: str, since: str | None, until: str) -> tuple[Arrival, ...]:
        return self._project.arrivals(branch, since, until)

    def holds(self, branch: str, commit: str) -> bool:
        return self._project.holds(branch, commit)

    def reached(self, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]:
        return self._project.reached(tips)

    def origin(self) -> str | None:
        return self._project.origin()
