"""Feste Teams: wen der Nutzer in einem Büro zusammen startet (docs/spec.md, Abschnitt 8).

Das erste in der Liste ist das Standardteam. So gibt es immer genau eines.
"""

import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from officorama.board.domain.actors import Actor
from officorama.shared.language import Sentence, sentence
from officorama.steuerung.domain.models import ModelChoice
from officorama.team.domain.founding import MOST_ROLES, accepted

MOST_SQUADS = 12
LONGEST_NAME = 40
LONGEST_TASK = 2000


class SquadRefusedError(Exception):
    """Damit geht es nicht. `why` steht so in der Oberfläche."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


@dataclass(frozen=True, slots=True)
class SquadMember:
    role: str
    model: ModelChoice | None = None
    """`None`: was der Nutzer für die Rolle gewählt hat."""
    resume: bool = False
    """Mit dem letzten Gespräch dieser Rolle weitermachen, statt neu zu beginnen."""
    task: str = ""
    """Der erste Auftrag. Er kommt als Nachricht an, nie im Befehl (ADR 0021)."""
    relieves: Actor | None = None
    """Wer am letzten Tag diese Rolle hatte: Ihre Karten gehen mit. Nur bei „Weitermachen“, in
    einem gespeicherten Team steht niemand."""


@dataclass(frozen=True, slots=True)
class Squad:
    name: str
    members: tuple[SquadMember, ...]


type Squads = tuple[Squad, ...]


def checked(squad: Squad) -> Squad:
    """So, wie es gespeichert wird. Eine Rolle muss es im Büro nicht geben: Ein kopiertes Team nennt
    auch welche, die dort noch fehlen."""
    name = _plain(squad.name)
    if not name:
        raise SquadRefusedError(sentence("squad.no_name"))
    if len(name) > LONGEST_NAME:
        raise SquadRefusedError(sentence("squad.name_too_long", longest=LONGEST_NAME))
    members = tuple(_checked(member) for member in squad.members)
    if not members:
        raise SquadRefusedError(sentence("squad.empty"))
    if len(members) > MOST_ROLES:
        raise SquadRefusedError(sentence("squad.too_many_members", most=MOST_ROLES))
    if len({member.role.casefold() for member in members}) < len(members):
        raise SquadRefusedError(sentence("squad.role_twice"))
    return Squad(name, members)


def kept(squads: Squads, squad: Squad, before: str | None = None) -> Squads:
    """Mit `squad` statt dem, das bisher `before` heißt; ohne `before` ist es ein neues."""
    new = checked(squad)
    if before is not None:
        found(squads, before)
    if any(_same(each.name, new.name) and each.name != before for each in squads):
        raise SquadRefusedError(sentence("squad.exists", name=new.name))
    if before is not None:
        return tuple(new if each.name == before else each for each in squads)
    if len(squads) >= MOST_SQUADS:
        raise SquadRefusedError(sentence("squad.too_many", most=MOST_SQUADS))
    return (*squads, new)


def without(squads: Squads, name: str) -> Squads:
    return tuple(each for each in squads if each.name != name)


def preferred(squads: Squads, name: str) -> Squads:
    """`name` ist jetzt das Standardteam."""
    return (found(squads, name), *without(squads, name))


def found(squads: Squads, name: str) -> Squad:
    squad = next((each for each in squads if each.name == name), None)
    if squad is None:
        raise SquadRefusedError(sentence("squad.unknown", name=name))
    return squad


def with_names(squads: Squads, called: Callable[[str], str]) -> Squads:
    """Mit den Namen, die die Rollen heute haben. Heißen zwei jetzt gleich, bleibt die erste."""

    def today(squad: Squad) -> Squad:
        members: dict[str, SquadMember] = {}
        for member in squad.members:
            role = called(member.role)
            members.setdefault(role.casefold(), replace(member, role=role))
        return replace(squad, members=tuple(members.values()))

    return tuple(today(squad) for squad in squads)


def readable(squads: Iterable[Squad]) -> Squads:
    """Was in einer von Hand geschriebenen Datei zu gebrauchen ist."""
    good: Squads = ()
    for squad in squads:
        try:
            good = kept(good, squad)
        except SquadRefusedError:
            continue
    return good


def _checked(member: SquadMember) -> SquadMember:
    role = accepted(member.role)
    if role is None:
        raise SquadRefusedError(sentence("squad.no_such_role", role=_plain(member.role)))
    task = member.task.strip()
    if len(task) > LONGEST_TASK:
        raise SquadRefusedError(sentence("squad.task_too_long", role=role, longest=LONGEST_TASK))
    return replace(member, role=role, task=task)


def _plain(text: str) -> str:
    """Eine Zeile ohne Steuerzeichen."""
    letters = (" " if unicodedata.category(each).startswith("C") else each for each in text)
    return " ".join("".join(letters).split())


def _same(one: str, other: str) -> bool:
    return one.casefold() == other.casefold()
