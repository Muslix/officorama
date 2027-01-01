"""Woher die Angaben kommen: aus dem Git eines Projekts oder einem Test."""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Protocol

from officorama.git.domain.branches import CommitContent, FileChange, Overview, RepositoryError
from officorama.git.domain.drift import Arrival, Drift
from officorama.git.domain.reach import Tip, Whereabouts
from officorama.git.domain.repository import Repository


class UnreadableError(RepositoryError):
    """Git ist da, sagt aber gerade nicht alles."""


class Project(Protocol):
    def read(self, since: datetime) -> Repository | None:
        """Commits ab `since`; `None`, wenn der Ordner kein Git hat.

        Ganz oder gar nicht: Fehlt auch nur ein Worktree, wirft es `UnreadableError`.
        """
        ...

    def overview(self, count: int) -> Overview:
        """Alles für die Git-Ansicht, mit den letzten `count` Commits. Das kostet mehr als `read`,
        darum nur, solange jemand hinsieht. Wirft `UnreadableError`.
        """
        ...

    def content(self, commit: str) -> CommitContent:
        """Wirft `UnknownCommitError` und `UnreadableError`."""
        ...

    def change(self, commit: str, path: str) -> FileChange:
        """Was der Commit an dieser Datei ändert. Wirft wie `content`."""
        ...

    def picture(self, commit: str, path: str) -> bytes:
        """Wie ein Bild nach dem Commit aussieht. Wirft wie `content`, auch, wenn er es löscht."""
        ...

    def drift(self, branches: Collection[str]) -> Drift | None:
        """Wie weit diese Branches vom neuesten Stand des Hauptbranches weg sind; `None`, wenn es
        keinen gibt. Wirft `UnreadableError`, wie die beiden nächsten."""
        ...

    def arrivals(self, branch: str, since: str | None, until: str) -> tuple[Arrival, ...]:
        """Was zwischen den Commits `since` und `until` in den Hauptbranch kam und Dateien
        ändert, an denen auch dieser Branch ist, das Neueste zuerst. Ohne `since` alles, was
        ihm fehlt."""
        ...

    def holds(self, branch: str, commit: str) -> bool:
        """Ob der Branch diesen Commit schon hat."""
        ...

    def reached(self, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]:
        """Welche dieser Commits schon im Hauptbranch sind, auch nach einem Squash. Wirft
        `UnreadableError`; weiß Git es nur bei einem nicht, steht das dort."""
        ...

    def origin(self) -> str | None:
        """Die Adresse von `origin`, wie Git sie benutzt; `None`, wenn es keins gibt. Darin kann ein
        Kennwort stehen: nie anzeigen. Wirft `UnreadableError`."""
        ...
