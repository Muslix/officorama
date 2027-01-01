"""Was ein Büro tut, wenn jemand mit seiner Karte fertig ist (docs/spec.md, Abschnitt 8)."""

from dataclasses import dataclass
from enum import StrEnum

SMALL = 80_000
"""Tokens. So wenig Kontext mitzunehmen kostet kaum etwas."""
LEAST, MOST = 0, 1_000_000


class Mode(StrEnum):
    """Die deutschen Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    OFF = "aus"
    ASK = "fragen"
    """Ein Knopf an der Person."""
    ALONE = "von_selbst"


@dataclass(frozen=True, slots=True)
class OfficeFreshness:
    mode: Mode = Mode.ASK
    small: int = SMALL
    """Mit weniger Kontext macht sie im selben Gespräch weiter."""
