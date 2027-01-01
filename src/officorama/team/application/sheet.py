"""`AUFGABEN.md` eines Projekts, ganz und so, wie sie gerade dasteht. Geschrieben wird sie nie."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from officorama.team.ports.project import Project, UnreadableError

PATH = "docs/team/AUFGABEN.md"


@dataclass(frozen=True, slots=True)
class TaskSheet:
    text: str
    changed: datetime


class SheetUnreadableError(Exception):
    """Sie ist da, lässt sich aber gerade nicht lesen."""


class TaskSheets:
    def __init__(self, project: Callable[[str], Project]) -> None:
        self._project = project

    def read(self, folder: str) -> TaskSheet | None:
        """`None`, wenn es sie nicht gibt. Wirft `SheetUnreadableError`."""
        try:
            page = self._project(folder).page("team/AUFGABEN.md")
        except UnreadableError as error:
            raise SheetUnreadableError from error
        return TaskSheet(page.text, page.changed) if page else None
