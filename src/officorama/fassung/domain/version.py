"""Versionen wie `v0.12.0`. Dazwischen liegende Stände heißen in Git `v0.12.0-3-gcf04c60`."""

import re
from dataclasses import dataclass
from typing import Self

_NAME = re.compile(r"v(\d{1,6})\.(\d{1,6})\.(\d{1,6})")


@dataclass(frozen=True, slots=True, order=True)
class Version:
    major: int
    minor: int
    patch: int

    @classmethod
    def exactly(cls, name: str) -> Self | None:
        found = _NAME.fullmatch(name)
        return cls(*map(int, found.groups())) if found else None

    @classmethod
    def at_least(cls, name: str) -> Self | None:
        """Das letzte Release, das in diesem Stand steckt; `None`, wenn es niemand weiß."""
        found = _NAME.match(name)
        return cls(*map(int, found.groups())) if found else None

    def __str__(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"
