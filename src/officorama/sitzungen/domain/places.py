"""Ordner, in denen zuletzt eine Sitzung lief: Daraus schlägt das Büro neue Büros vor."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import PureWindowsPath

_WORKTREE = re.compile(r"[\\/]\.claude[\\/]worktrees[\\/].*", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True, slots=True)
class Place:
    folder: str
    last: datetime
    """Wann dort zuletzt etwas geschah."""


def latest(places: Iterable[Place]) -> list[Place]:
    """Jeder Ordner einmal, das Neueste zuerst. Ein Worktree zählt zu seinem Projekt."""
    projects = [replace(place, folder=_WORKTREE.sub("", place.folder)) for place in places]
    found: dict[PureWindowsPath, Place] = {}
    for place in sorted(projects, key=lambda place: place.last, reverse=True):
        found.setdefault(PureWindowsPath(place.folder), place)
    return list(found.values())
