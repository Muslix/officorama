"""Wie viele von einem schweren Programm zugleich laufen dürfen, so wie der Nutzer es schreibt:
„Blender: 2“."""

import re
from collections.abc import Iterable, Mapping

from officorama.last.domain.programs import HELPERS, NAMELESS, program
from officorama.shared.language import SpokenError, sentence

MOST = 16
"""Mehr als so viele Plätze hat kein Programm."""
_ROW = re.compile(r"(?P<name>.+?)\s*[:=]\s*(?P<most>\d{1,4})")


class UnfitLimitError(SpokenError):
    """So lässt sich keine Grenze verstehen. Der Satz steht so in der Oberfläche."""


def called(name: str) -> str:
    """Wie das Büro dieses Programm nennt, auch wenn jemand `blender.exe` schreibt."""
    return program(name.strip())


def same(one: str, other: str) -> bool:
    return one.casefold() == other.casefold()


def limits_of(rows: Iterable[str]) -> dict[str, int]:
    """Wirft `UnfitLimitError`."""
    limits: dict[str, int] = {}
    for row in rows:
        found = _ROW.fullmatch(row.strip())
        if found is None:
            raise UnfitLimitError(sentence("slots.unfit_row", row=row))
        name, most = called(found["name"]), int(found["most"])
        if name in (HELPERS, NAMELESS):
            raise UnfitLimitError(sentence("slots.no_program", name=found["name"]))
        if not 1 <= most <= MOST:
            raise UnfitLimitError(sentence("slots.out_of_bounds", name=name, most=MOST))
        if most_of(limits, name) is not None:
            raise UnfitLimitError(sentence("slots.twice", name=name))
        limits[name] = most
    return limits


def written(limits: Mapping[str, int]) -> tuple[str, ...]:
    return tuple(f"{name}: {most}" for name, most in limits.items())


def most_of(limits: Mapping[str, int], name: str) -> int | None:
    """`None`: Für dieses Programm gibt es keine Grenze."""
    return next((most for each, most in limits.items() if same(each, name)), None)
