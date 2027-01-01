"""Nächste Aufgabe von selbst: was der Nutzer dafür in einem Büro einstellt (docs/spec.md, 8)."""

from dataclasses import dataclass, replace
from datetime import datetime

AT_ONCE = 4
WEEK = 90
MOST_AT_ONCE = 20


@dataclass(frozen=True, slots=True)
class OfficeDispatch:
    on: bool = False
    at_once: int = AT_ONCE
    """So viele arbeiten höchstens zugleich, damit noch jemand etwas bekommt."""
    week: int = WEEK
    """Ab so viel Prozent des Wochenlimits geht nichts mehr hinaus."""
    resting: datetime | None = None
    """Seit wann Feierabend ist. Weiter geht es erst, wenn der Nutzer es sagt."""
    spared: frozenset[str] = frozenset()
    """Rollen, die auch dann nichts prüfen, wenn kein Tester kann."""

    @property
    def runs(self) -> bool:
        return self.on and self.resting is None

    def spares(self, role: str) -> bool:
        return role.casefold() in {each.casefold() for each in self.spared}

    def sparing(self, role: str, *, spared: bool) -> OfficeDispatch:
        others = frozenset(each for each in self.spared if each.casefold() != role.casefold())
        return replace(self, spared=others | {role} if spared else others)
