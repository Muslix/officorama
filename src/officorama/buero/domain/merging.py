"""Was ein Büro übers Zusammenführen eingestellt hat, und wann eine Karte dran ist (ADR 0063)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from officorama.board.domain.history import Entry, What

LONGEST_CHECK = 500
MINUTES = 10
MOST_MINUTES = 120


class Stop(StrEnum):
    """Warum von selbst gerade nichts zusammengeführt wird. Die Werte stehen in der Schnittstelle
    und, soweit sie bleiben, in der Liste der Büros."""

    BY_HAND = "von_hand"
    MAIN_RED = "hauptbranch_rot"
    REFUSED = "abgelehnt"
    PROTECTED = "geschuetzt"
    EVENING = "feierabend"
    HOLD = "hold"


LASTING = (Stop.BY_HAND, Stop.MAIN_RED, Stop.REFUSED, Stop.PROTECTED)
"""Diese enden erst, wenn der Nutzer „Weiter“ sagt, auch nach einem Neustart."""


@dataclass(frozen=True, slots=True)
class OfficeMerging:
    check: str = ""
    """Der Prüfbefehl. Er läuft auf diesem PC, bevor das Büro pusht; leer: keiner."""
    minutes: int = MINUTES
    """So lange darf er dauern."""
    alone: bool = False
    """Ob es Geprüftes von selbst zusammenführt (ADR 0065)."""
    stop: Stop | None = None
    """Einer aus `LASTING`."""
    stopped_at: int | None = None
    """Die Karte, an der es auffiel."""

    def checking_with(self, check: str) -> OfficeMerging:
        """Ohne Prüfbefehl führt es nichts von selbst zusammen."""
        kept = replace(self, check=check)
        return kept if check else replace(kept.going_on(), alone=False)

    def by_itself(self, *, on: bool) -> OfficeMerging:
        """Wer es einschaltet, will nicht, dass ein alter Halt noch gilt."""
        return self if on is self.alone else replace(self.going_on(), alone=on)

    def stopping(self, stop: Stop, card: int | None = None) -> OfficeMerging:
        return replace(self, stop=stop, stopped_at=card)

    def going_on(self) -> OfficeMerging:
        return replace(self, stop=None, stopped_at=None)


def approved_by(entries: Sequence[Entry]) -> Entry | None:
    """Das letzte „gut“, wenn die Karte danach nicht wieder aufging."""
    judged = [each for each in entries if each.what in _JUDGED]
    return judged[-1] if judged and judged[-1].what is What.APPROVED else None


def merged_with(entries: Sequence[Entry]) -> str | None:
    """Mit welchem Commit das Büro sie seit dem letzten „gut“ zusammengeführt hat."""
    for each in reversed(entries):
        if each.what is What.MERGED:
            return each.text
        if each.what in _JUDGED:
            return None
    return None


_JUDGED = (What.APPROVED, What.REOPENED, What.CHECK_AGAIN)
