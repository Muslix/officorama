"""Gleiche Fehlertexte zusammenfassen und zwischen zwei Zeiträumen vergleichen."""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum

NO_TEXT = "(ohne Text)"  # kein Text: Daran erkennt ihn der Bericht, erst dort wird er zum Satz.
_NUMBERS = re.compile(r"0x[0-9a-f]+|\d+", re.I)


def without_numbers(error: str) -> str:
    """Daran erkennen wir einen Fehler wieder: „Zeile 12“ und „Zeile 14“ sind derselbe."""
    return _NUMBERS.sub("#", error).strip() or NO_TEXT


class Change(StrEnum):
    """So stehen sie in JSON, in jeder Sprache gleich."""

    NEW = "neu"
    BACK = "wieder da"  # kein Text: Wert der Schnittstelle.
    """Im Zeitraum davor kam er nicht vor, noch früher schon."""
    STAYED = "geblieben"
    GONE = "weg"


@dataclass(frozen=True, slots=True)
class FailureChange:
    text: str
    change: Change
    before: int
    after: int


def changes(
    before: Mapping[str, int],
    after: Mapping[str, int],
    earlier: Collection[str],
) -> tuple[FailureChange, ...]:
    """Was neu ist, steht vorn, darin das Häufigste zuerst."""

    def change(text: str) -> Change:
        if text not in after:
            return Change.GONE
        if text in before:
            return Change.STAYED
        return Change.BACK if text in earlier else Change.NEW

    order = list(Change)
    found = (
        FailureChange(text, change(text), before.get(text, 0), after.get(text, 0))
        for text in {**before, **after}
    )
    return tuple(
        sorted(
            found,
            key=lambda each: (
                order.index(each.change),
                -max(each.after, each.before),
                each.text,
            ),
        )
    )


def most_frequent(counted: Mapping[str, int]) -> tuple[tuple[str, int], ...]:
    return tuple(sorted(counted.items(), key=lambda item: (-item[1], item[0])))
