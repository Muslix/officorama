"""Woher das Umstellen `AUFGABEN.md` bekommt: aus dem Projekt, in der Vorführung erfunden."""

from typing import Protocol

from officorama.team.application.sheet import TaskSheet


class Sheets(Protocol):
    def read(self, folder: str) -> TaskSheet | None:
        """`folder` ist der eines Büros. `None`, wenn es sie dort nicht gibt. Wirft
        `SheetUnreadableError`."""
        ...
