"""Woher die Git-Ansicht kommt."""

from collections.abc import Collection, Mapping
from typing import Protocol

from officorama.buero.domain.readings import Office
from officorama.git.domain.branches import CommitContent, FileChange, Overview
from officorama.git.domain.drift import Arrival, Drift
from officorama.git.domain.reach import Tip, Whereabouts


class GitBook(Protocol):
    """Alle warten auf Git und werfen `RepositoryError`."""

    def overview(self, office: Office, count: int) -> Overview:
        """`count` Commits im Verlauf, das Neueste zuerst."""
        ...

    def content(self, office: Office, commit: str) -> CommitContent: ...

    def change(self, office: Office, commit: str, path: str) -> FileChange: ...

    def picture(self, office: Office, commit: str, path: str) -> bytes: ...

    def drift(self, office: Office, branches: Collection[str]) -> Drift | None:
        """Siehe `Project.drift`, wie die beiden nächsten."""
        ...

    def arrivals(
        self, office: Office, branch: str, since: str | None, until: str
    ) -> tuple[Arrival, ...]: ...

    def holds(self, office: Office, branch: str, commit: str) -> bool: ...

    def reached(self, office: Office, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]: ...
