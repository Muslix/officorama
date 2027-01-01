"""Werte aus einer JSON, die jeder geschrieben haben kann: Was nicht passt, wirft nicht."""

from typing import cast

type Pair = tuple[int, int]

_LARGEST_NUMBER = 1_000_000_000
"""Was darüber liegt, ist kein Bildpunkt. Eine ganze Zahl kann in JSON Tausende Stellen haben."""


def table(raw: object) -> dict[str, object]:
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def word(raw: object, otherwise: str) -> str:
    return raw.strip()[:80] if isinstance(raw, str) and raw.strip() else otherwise


def numbers_in(raw: object) -> list[int] | None:
    if not isinstance(raw, list):
        return None
    numbers: list[int] = []
    for each in cast("list[object]", raw):
        if isinstance(each, bool) or not isinstance(each, (int, float)):
            return None
        if not abs(each) <= _LARGEST_NUMBER:  # Auch NaN fällt hier heraus.
            return None
        numbers.append(round(each))
    return numbers


def pair(raw: object) -> Pair | None:
    numbers = numbers_in(raw)
    return (numbers[0], numbers[1]) if numbers and len(numbers) == 2 else None


def count_in(raw: object) -> int:
    """0, wenn es keine Anzahl ist."""
    if isinstance(raw, bool) or not isinstance(raw, int):
        return 0
    return max(0, raw)
