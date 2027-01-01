"""Ein festes Team kommt ins Büro: wer schon da ist, wer gerade startet und bei wem es nicht ging
(docs/spec.md, Abschnitt 8)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.buero.domain.squads import Squad, SquadMember
from officorama.shared.language import Sentence
from officorama.shared.roles import is_lead

PATIENCE = timedelta(seconds=15)
"""So lange wartet der Nächste darauf, dass sich der Vorige meldet."""
SHOWN_FOR = timedelta(seconds=30)
"""So lange steht noch da, dass alles geklappt hat."""


class Turnout(StrEnum):
    WAITING = "wartet"
    STARTING = "startet"
    SILENT = "still"
    """Gestartet, hat sich aber noch nicht gemeldet."""
    HERE = "da"
    ALREADY = "war_da"
    """War schon da oder kam ohne uns. Niemand startet zweimal."""
    FAILED = "gescheitert"
    CANCELLED = "abgebrochen"


_OPEN = {Turnout.WAITING, Turnout.STARTING}
_FINE = {Turnout.HERE, Turnout.ALREADY, Turnout.CANCELLED}


@dataclass(frozen=True, slots=True)
class Recruit:
    member: SquadMember
    turnout: Turnout
    since: datetime
    why: Sentence | None = None
    """Warum es nicht ging."""
    fresh: bool = False
    """Sollte ihr letztes Gespräch fortsetzen, aber es gibt keines mehr."""

    @property
    def role(self) -> str:
        return self.member.role


@dataclass(frozen=True, slots=True)
class Muster:
    squad: str
    recruits: tuple[Recruit, ...]
    """In der Reihenfolge, in der sie kommen."""

    @property
    def runs(self) -> bool:
        return any(each.turnout in _OPEN for each in self.recruits)

    @property
    def next(self) -> Recruit | None:
        """Wer jetzt an der Reihe ist; `None`, solange der Vorige sich nicht gemeldet hat."""
        if any(each.turnout is Turnout.STARTING for each in self.recruits):
            return None
        return next((each for each in self.recruits if each.turnout is Turnout.WAITING), None)

    def is_history(self, now: datetime) -> bool:
        """Alles ging gut, und der Nutzer hat es gesehen."""
        return all(
            each.turnout in _FINE and now - each.since >= SHOWN_FOR for each in self.recruits
        )

    def seen(self, here: Collection[str], failed: Mapping[str, Sentence], now: datetime) -> Muster:
        """`here`: Mit diesen Rollen hat sich jemand gemeldet. `failed`: Bei diesen scheiterte der
        Start erst, als das Fenster schon offen war, und warum."""
        recruits = tuple(_seen(each, here, failed, now) for each in self.recruits)
        return replace(self, recruits=recruits)

    def turned(
        self, role: str, turnout: Turnout, now: datetime, why: Sentence | None = None
    ) -> Muster:
        return self.with_recruit(
            *(
                replace(each, turnout=turnout, since=now, why=why)
                for each in self.recruits
                if each.role == role
            )
        )

    def with_recruit(self, *changed: Recruit) -> Muster:
        new = {each.role: each for each in changed}
        return replace(self, recruits=tuple(new.get(each.role, each) for each in self.recruits))

    def cancelled(self, now: datetime) -> Muster:
        """Wer schon startet, kommt noch."""
        return self.with_recruit(
            *(
                replace(each, turnout=Turnout.CANCELLED, since=now)
                for each in self.recruits
                if each.turnout is Turnout.WAITING
            )
        )


def muster_of(squad: Squad, roles: Collection[str], now: datetime) -> Muster:
    """Nur mit `roles`, die Leitung zuerst: Sie verteilt, was die anderen tun."""
    chosen = [member for member in squad.members if member.role in roles]
    chosen.sort(key=lambda member: not is_lead(member.role))
    return Muster(squad.name, tuple(Recruit(each, Turnout.WAITING, now) for each in chosen))


def _seen(
    recruit: Recruit, here: Collection[str], failed: Mapping[str, Sentence], now: datetime
) -> Recruit:
    if recruit.turnout not in {Turnout.STARTING, Turnout.SILENT, Turnout.HERE}:
        return recruit
    if recruit.role in here:
        arrived = recruit.turnout is Turnout.HERE
        return recruit if arrived else replace(recruit, turnout=Turnout.HERE, since=now)
    if why := failed.get(recruit.role):  # Auch, wenn sie sich davor noch kurz gemeldet hat.
        return replace(recruit, turnout=Turnout.FAILED, since=now, why=why)
    if recruit.turnout is Turnout.STARTING and now - recruit.since >= PATIENCE:
        return replace(recruit, turnout=Turnout.SILENT, since=now)
    return recruit
