"""Welche Rolle in einem Büro welchen Platz hat (docs/spec.md, Abschnitt 4).

Die neun Plätze sind in jedem Büro dieselben. Wem sie gehören, hängt an den Rollen des Projekts. Die
Kennungen in `Desk` heißen nach dem ersten Projekt und sagen nichts darüber, wer dort sitzt.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from officorama.buero.domain.readings import Desk
from officorama.buero.domain.roles import GUESTS
from officorama.shared.roles import Part, is_examiner, is_lead, lead_of, part_of

_HOMES = {
    Part.LEAD: Desk.LEAD,
    Part.GAME: Desk.GAME,
    Part.ART: Desk.ART,
    Part.INDUSTRY: Desk.INDUSTRY,
    Part.PERFORMANCE: Desk.PERFORMANCE,
    Part.TESTER: Desk.TESTER,
}
"""Hier saßen diese Rollen schon, als es nur ein Projekt gab, und dort sitzen sie weiter."""
_FOR_ROLES = tuple(desk for desk in Desk if desk is not Desk.LEAD)
_FOR_GUESTS = (Desk.FREE_1, Desk.FREE_2, Desk.FREE_3, *reversed(_FOR_ROLES[:-3]))
"""Von der anderen Seite her: So bleibt für die nächste Rolle am längsten Platz."""


@dataclass(frozen=True, slots=True)
class Guest:
    id: str
    role: str | None
    desk: Desk | None = None
    """Wo er bisher sitzt."""
    seated_as: str | None = None
    """Welche Rolle er hatte, als er sich setzte."""

    @property
    def settled(self) -> bool:
        return self.desk is not None and self.seated_as == self.role


@dataclass(frozen=True, slots=True)
class SeatPlan:
    here: Mapping[str, Desk] = field(default_factory=dict[str, Desk])
    """Je Rolle, die es im Büro gibt. Wer hier fehlt, hat keinen eigenen Platz."""
    former: Mapping[str, Desk] = field(default_factory=dict[str, Desk])
    """Rollen, die gerade fehlen. Kommen sie wieder, etwa weil jemand `ABLAUF.md` nur umgebaut hat,
    sitzen sie wie vorher; bis dahin darf den Platz haben, wer ihn braucht."""
    held: bool = False
    """Das Team ist gerade nicht bekannt: Den Platz einer fehlenden Rolle bekommt niemand."""

    def of(self, role: str | None) -> Desk | None:
        """Der Leitung gehört ihr Platz auch dort, wo sie nicht in der Liste steht."""
        return self.here.get(role or "", Desk.LEAD if is_lead(role) else None)

    @property
    def open(self) -> tuple[Desk, ...]:
        """Für alle ohne eigenen Platz, in dieser Reihenfolge."""
        former = [desk for desk in _FOR_GUESTS if desk in self.former.values()]
        free = [desk for desk in _FOR_GUESTS if desk not in former and self.may_stay(desk)]
        return (*free, *(() if self.held else filter(self.may_stay, former)))

    def may_stay(self, desk: Desk | None) -> bool:
        """Ob dort sitzen bleiben darf, wer keinen eigenen Platz hat."""
        return desk in _FOR_GUESTS and desk not in self.here.values()

    @property
    def kept(self) -> Mapping[str, Desk]:
        """Zum Merken; was am längsten fehlt, steht vorn."""
        return {**self.former, **self.here}


def arranged(
    roles: Iterable[str],
    kept: Mapping[str, Desk],
    known: Sequence[Guest] = (),
    busy: Collection[Desk] = (),
    *,
    held: bool = False,
) -> SeatPlan:
    """Gibt jeder Rolle ihren Platz, in der Reihenfolge der Liste. Wer einen hat, behält ihn.

    `kept` ist, was zuletzt galt, `known`, wer hier schon einmal saß, und `busy`, wo gerade jemand
    sitzt oder heute saß: Dorthin kommt eine neue Rolle erst, wenn sonst nichts frei ist.
    Mit `held` bekommt keine neue Rolle einen Platz aus `kept`.
    """
    # Der Prüfer kommt nur zum Rückblick. Ein fester Platz fehlte denen, die jeden Tag da sind.
    wanted = [role for role in dict.fromkeys(roles) if not is_examiner(role)]
    here = _without_doubles({role: kept[role] for role in wanted if role in kept})
    former = {role: desk for role, desk in kept.items() if role not in wanted}
    new = [role for role in wanted if role not in here]

    reserved = set(former.values()) if held else set[Desk]()
    brought = {
        guest.desk: guest.role for guest in reversed(known) if guest.settled and guest.role in new
    }

    def settle(role: str, desk: Desk | None) -> None:
        if desk and role not in here and desk not in here.values() and desk not in reserved:
            here[role] = desk

    for role in new:
        part = part_of(role)
        home = _HOMES.get(part) if part else None
        if brought.get(home, role) == role:  # Sonst sitzt dort schon eine andere.
            settle(role, home)
    for role in new:
        for guest in known:
            if guest.role == role and guest.settled and guest.desk is not Desk.LEAD:
                settle(role, guest.desk)
    for role in new:
        free = [desk for desk in _FOR_ROLES if desk not in {*here.values(), *reserved}]
        rank = sorted(free, key=lambda desk: (desk in busy, desk in former.values()))
        settle(role, next(iter(rank), None))
    return SeatPlan(
        here, {role: desk for role, desk in former.items() if desk not in here.values()}, held
    )


def brought(
    roles: Iterable[str | None], kept: Collection[str], offered: Iterable[str] = ()
) -> list[str]:
    """Kennt das Büro sein Team nicht, gibt es die Rollen, die jemand mitbringt. Die aus den
    fertigen Vorlagen sitzen auch dann an einem freien Tisch, außer das Team hatte sie. Bringt
    niemand die Leitung mit, heißt sie wie unter `offered`, den Rollen zur Auswahl."""
    own = [role for role in roles if role and (role not in GUESTS or role in kept)]
    return [lead_of((*own, *offered)), *own]


def carried(
    kept: Mapping[str, Desk], names: Mapping[str, str], here: Collection[str] = ()
) -> Mapping[str, Desk]:
    """`kept` mit den Namen von heute: Eine umbenannte Rolle nimmt ihren Platz mit.

    `names` nennt zu früheren Namen den heutigen, `here` die Rollen, die es schon gab: Heißt eine
    andere jetzt wie sie, bleiben sie, wo sie sind.
    """
    before = {role: desk for role, desk in kept.items() if names.get(role, role) == role}
    moved = {
        names[role]: desk
        for role, desk in kept.items()
        if role not in before and names[role] not in here
    }
    return {role: desk for role, desk in before.items() if role not in moved} | moved


def _without_doubles(places: Mapping[str, Desk]) -> dict[str, Desk]:
    """Die Datei könnte jemand geändert haben."""
    single: dict[str, Desk] = {}
    for role, desk in places.items():
        if desk not in single.values() and (desk is Desk.LEAD) == is_lead(role):
            single[role] = desk
    return single
