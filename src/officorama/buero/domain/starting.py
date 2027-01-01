"""Was beim Starten einer Sitzung gilt (docs/spec.md, Abschnitt 8)."""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from itertools import islice

from officorama.buero.domain.offers import Offer
from officorama.buero.domain.readings import Condition, Person
from officorama.buero.domain.roles import GUESTS, only_names_role, role_by_name, role_by_words
from officorama.buero.domain.spending import Former
from officorama.shared.language import Language, Sentence, sentence, speaking
from officorama.sitzungen.domain.earlier import EarlierSession

CHOICE = 5
"""So viele frühere Sitzungen einer Rolle stehen zur Wahl."""
LONGEST_TITLE = 80


class UnknownRoleError(Exception):
    """Nur `GUESTS` und die Rollen, die `Crew.offers` nennt: Ungeprüfter Text steht nie in
    einem Befehl."""


class RoleTakenError(Exception):
    """Mit dieser Rolle läuft in diesem Büro schon jemand. Der Nutzer muss es wollen."""


class RoleStartingError(Exception):
    """Mit dieser Rolle startet hier gerade jemand."""


class UnknownSessionError(Exception):
    """Diese Sitzung gibt es nicht, oder ihr Ordner ist nicht mehr da."""


class NoStartsError(Exception):
    """Sitzungen lassen sich hier nicht starten."""


class SwitchingError(Exception):
    """Gleich gilt eine andere Fassung des Programms. Bis dahin startet niemand mehr."""


@dataclass(frozen=True, slots=True)
class Earlier:
    """Eine frühere Sitzung, wie sie zur Wahl steht."""

    id: str
    folder: str
    last: datetime
    title: str | Sentence
    """Was jemand schrieb, sonst dass es keinen gibt."""
    role: str | None
    model: str = ""
    """Kennung des Modells, das zuletzt antwortete; leer, wenn unbekannt."""


def as_choice(
    session: EarlierSession, known: Mapping[str, Former], team: Collection[str] = ()
) -> Earlier:
    """`known` nennt je Sitzung, als wen das Büro sie kennt, `team` die Rollen des Büros."""
    name = session.name.strip()
    owner = known.get(session.id)
    role = (
        (owner and owner.role) or role_by_name(name, team) or role_by_words(session.opening, team)
    )
    first = " ".join((session.opening or ("",))[0].split())
    # „Spiel (Mein Spiel)“ heißen alle dieser Rolle, daran erkennt sie niemand.
    title = (name if name and not only_names_role(name, role) else session.title) or first
    if len(title) > LONGEST_TITLE:
        title = title[: LONGEST_TITLE - 1].rstrip() + "…"
    shown = title or sentence("starting.untitled")
    return Earlier(session.id, session.folder, session.last, shown, role, session.model)


def choices(earlier: Iterable[Earlier], role: str, running: Collection[str]) -> tuple[Earlier, ...]:
    fitting = (each for each in earlier if each.role == role and each.id not in running)
    return tuple(islice(fitting, CHOICE))


def first_task(role: str, language: Language = Language.GERMAN) -> str:
    """Damit beginnt, wer jemanden ablöst. Eine Zeile ohne Anführungszeichen, wie `introduction`.

    `role` ist geprüft, siehe `startable`.
    """
    return speaking(language)(sentence("to_session.first_task", role=role))


def task_to_come(role: str | None, language: Language = Language.GERMAN) -> str:
    """Damit beginnt, wer einen ersten Auftrag hat. Der Auftrag selbst kommt als Nachricht."""
    come = sentence("to_session.task_to_come")
    return speaking(language)(sentence("to_session.task_to_come_as", role=role) if role else come)


def is_taken(people: Iterable[Person], office: str, role: str) -> bool:
    return role in taken(people, office)


def taken(people: Iterable[Person], office: str) -> frozenset[str]:
    """Diese Rollen hat in diesem Büro gerade jemand. Wessen Start scheiterte, hat keine."""
    return frozenset(
        person.role
        for person in people
        if person.office == office
        and person.role
        and person.condition is not Condition.AWAY
        and not (person.terminal and person.terminal.is_lost)
    )


def startable(role: str, offers: Iterable[Offer]) -> str:
    if role not in GUESTS and all(role != offer.role for offer in offers):
        raise UnknownRoleError
    return role
