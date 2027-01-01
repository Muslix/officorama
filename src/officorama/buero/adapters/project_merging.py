"""Zusammenführen im Projekt eines Büros."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from officorama.buero.domain.readings import Office
from officorama.buero.ports.merging import Merger
from officorama.git.application.merging import Course, Merging
from officorama.git.domain.merging import Landing, Merged, Wanted


class ProjectMerging(Merger):
    def __init__(self, merging: Merging) -> None:
        self._merging = merging

    def merge(
        self,
        office: Office,
        wanted: Wanted,
        course: Course,
        landed: Callable[[Landing], None],
        free: Callable[[], bool],
    ) -> Merged:
        return self._merging.merge(Path(office.folder), wanted, course, landed, free)

    def resume(self, office: Office, landed: Callable[[Landing], None]) -> None:
        self._merging.resume(Path(office.folder), landed)

    def still_checked(self, office: Office, branch: str, approved: datetime) -> bool | None:
        return self._merging.still_checked(Path(office.folder), branch, approved)
