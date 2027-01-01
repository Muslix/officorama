"""Eine Änderung aus einem Meeting ist eine Regel: Sie gilt erst, wenn der Nutzer zustimmt oder die
Leitung, wo er es ihr überlässt, und gemessen wird erst, wenn jemand sie kennt
(docs/adr/0077-meeting-mit-moderator.md).

Die deutschen Werte der Aufzählungen stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.observations import Reached

PROVEN = 2
"""So oft muss sie geholfen haben, dann steht sie fest."""


class Standing(StrEnum):
    PROPOSED = "vorgeschlagen"
    """Noch hat niemand entschieden."""
    VALID = "gilt"
    FIRM = "fest"
    """Zweimal bewährt. Danach fragt kein Meeting mehr nach ihr."""
    DECLINED = "abgelehnt"
    DROPPED = "verworfen"
    """Sie half nicht, oder der Nutzer will sie nicht mehr."""


class Decision(StrEnum):
    CONFIRM = "bestaetigen"
    DECLINE = "ablehnen"
    DROP = "beenden"


@dataclass(frozen=True, slots=True)
class Decided:
    who: Actor
    at: datetime
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Rule:
    meeting: int
    """In dieser Runde wurde sie vorgeschlagen."""
    standing: Standing = Standing.PROPOSED
    roles: tuple[str, ...] = ()
    """Für wen sie ist. Leer: für alle."""
    sources: tuple[int, ...] = ()
    """Nummern der Beiträge, aus denen sie entstand."""
    helped: int = 0
    """In so vielen Meetings hatte sie geholfen."""
    cases: int = 0
    """So viele Fälle danach gab es beim letzten Mal. Dieselben beweisen nicht zweimal etwas."""
    reached: tuple[Reached, ...] = ()
    """Wer sie schon kennt."""
    measured: bool = False
    """Ob die Messung läuft. Sie beginnt mit dem Ersten, der sie kennt, und nie noch einmal."""
    spared: tuple[str, ...] = ()
    """Bei diesen zog der Nutzer den Hinweis zurück. Im Einstieg lesen sie die Regel trotzdem."""
    owed: tuple[Actor, ...] = ()
    """Wer sie kennt und noch nicht weiß, dass sie nicht mehr gilt."""
    decided: Decided | None = None
    """Die letzte Entscheidung über sie, vom Nutzer, von der Leitung oder im Meeting."""
    place: int | None = None
    """Wo sie zwischen den Arbeitsregeln steht (`guidelines.py`); `None`: noch nicht eingeordnet."""

    @property
    def is_valid(self) -> bool:
        return self.standing in (Standing.VALID, Standing.FIRM)

    @property
    def ended(self) -> datetime | None:
        """Seit wann sie nicht mehr gilt."""
        return self.decided.at if self.decided and self.standing is Standing.DROPPED else None

    def is_for(self, actor: Actor) -> bool:
        return self.is_valid and (not self.roles or self._role_of(actor) is not None)

    def lacks(self, actor: Actor) -> bool:
        """Ob sie für ihn ist und er sie noch nicht kennt."""
        return self.is_for(actor) and all(each.who.id != actor.id for each in self.reached)

    def reaches(self, actor: Actor, at: datetime) -> Reached:
        return Reached(self._role_of(actor) or "", actor, at)

    def _role_of(self, actor: Actor) -> str | None:
        return next((role for role in self.roles if Meant(role).means(actor)), None)
