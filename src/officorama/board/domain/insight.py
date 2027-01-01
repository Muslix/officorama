"""Was einer herausfand oder der Nutzer entschied und alle wiederfinden sollen.

Die deutschen Werte der Aufzählung stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.board.domain.actors import Actor

UNREAD = timedelta(days=60)
"""Was so lange niemand gelesen hat, soll jemand prüfen."""


class Kind(StrEnum):
    DECISION = "entscheidung"
    """Trifft und ändert nur der Nutzer."""
    TECHNIQUE = "technik"
    PITFALL = "stolperfalle"


@dataclass(frozen=True, slots=True)
class Insight:
    """Ein Eintrag. Sein Text ändert sich nie: Stimmt er nicht mehr, ersetzt ihn ein neuer."""

    number: int
    kind: Kind
    title: str
    text: str
    by: Actor
    at: datetime
    read: datetime
    """Wann ihn zuletzt jemand las oder der Nutzer sagte, dass er noch gilt."""
    reason: str = ""
    """Warum der Nutzer so entschied."""
    proof: str = ""
    roles: tuple[str, ...] = ()
    """Für wen er ist. Leer: für alle."""
    question: int | None = None
    """Aus der Antwort auf diese Frage."""
    outdated: bool = False
    replaced_by: int | None = None
    """Dann ist er auch überholt."""
    origin: str = ""
    """Woran man wiedererkennt, was aus einer Datei des Projekts kam."""
    hidden: bool = False
    proposed: bool = False
    """Kam als Beitrag herein (`observations.py`), und der Nutzer hat ihn noch nicht bestätigt. Er
    gilt trotzdem schon."""

    @property
    def is_valid(self) -> bool:
        return not self.outdated and not self.hidden

    @property
    def check_from(self) -> datetime:
        """Ab wann ihn jemand prüfen soll, wenn ihn bis dahin niemand liest."""
        return self.read + UNREAD
