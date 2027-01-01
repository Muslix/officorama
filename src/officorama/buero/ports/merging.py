"""Wer einen Branch zusammenführt."""

from collections.abc import Callable
from datetime import datetime
from typing import Protocol

from officorama.buero.domain.readings import Office
from officorama.git.application.merging import Course
from officorama.git.domain.merging import Landing, Merged, Wanted


class Merger(Protocol):
    """Siehe `git.application.merging.Merging`."""

    def merge(
        self,
        office: Office,
        wanted: Wanted,
        course: Course,
        landed: Callable[[Landing], None],
        free: Callable[[], bool],
    ) -> Merged: ...

    def resume(self, office: Office, landed: Callable[[Landing], None]) -> None: ...

    def still_checked(self, office: Office, branch: str, approved: datetime) -> bool | None: ...
