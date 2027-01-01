"""Zu wem die Antwort des Nutzers jetzt geht (docs/adr/0071-antworten-zustellen.md)."""

from collections.abc import Iterable, Sequence

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.delivery import Stand
from officorama.board.domain.replies import Reply, Wanted
from officorama.buero.domain.readings import Condition, Person

UNDELIVERABLE = "zustellung"
"""So beginnt die Kennung der Zeile in „Für dich“."""


def undeliverable(office: str, reply: Reply) -> str | None:
    """Kennung der Zeile in „Für dich“, wenn das Büro diese Antwort nicht zustellen kann. Eine
    geänderte Antwort ist etwas Neues."""
    if reply.delivery.stand is not Stand.BLOCKED:
        return None
    return f"{UNDELIVERABLE}:{office}:{reply.number}:{reply.question.version}"


def recipient(wanted: Wanted, office: str, people: Iterable[Person]) -> Person | None:
    """Wer da ist und sie braucht. `None`, wenn sie warten muss."""
    everyone = [each for each in people if each.office == office]
    here = [each for each in everyone if _is_here(each)]
    for known in _known(wanted):
        if found := next((each for each in here if each.id == known), None):
            return found
    meant = _today(wanted, everyone)
    fitting = [each for each in here if any(one.means(as_actor(each)) for one in meant)]
    return next((each for each in fitting if can_be_told(each)), fitting[0] if fitting else None)


def _known(wanted: Wanted) -> tuple[str, ...]:
    """Die Kennungen derer, die es am besten selbst bekommen."""
    person = wanted.meant.person
    return (*(actor.id for actor in wanted.first), *([person] if person else []))


def _today(wanted: Wanted, everyone: Sequence[Person]) -> tuple[Meant, ...]:
    """Heißt ihre Rolle inzwischen anders, gilt auch der neue Name. Kennt das Board nur die Kennung,
    steht die Rolle hier, auch wenn er heute schon gegangen ist."""
    roles_of = {each.id: each.own_role for each in everyone}
    roles = (roles_of.get(each) for each in _known(wanted))
    return (wanted.meant, *(Meant(role) for role in roles if role))


def _is_here(person: Person) -> bool:
    """Wer abgelöst ist, soll niemand mehr wecken. Ein Fenster ohne Sitzung liest nichts."""
    return (
        person.condition is not Condition.AWAY
        and not person.relieved
        and not (person.terminal and person.terminal.trouble)
    )


def can_be_told(person: Person) -> bool:
    return person.mailbox is not None and not person.mute


def as_actor(person: Person) -> Actor:
    return Actor(person.id, person.name, person.role)
