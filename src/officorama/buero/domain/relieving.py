"""Übergeben und mit einer frischen Sitzung weitermachen: wie weit es ist und was noch fehlt.

Alles kommt aus dem Stand, gemerkt wird nur der Wunsch (docs/adr/0035). Die deutschen Werte stehen
so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import PureWindowsPath

from officorama.board.domain.tally import Tally
from officorama.buero.domain.closing import uncommitted, unfinished, without_handover
from officorama.buero.domain.commits import is_working_there, touches
from officorama.buero.domain.handovers import Handover, HandoverStand
from officorama.buero.domain.offers import Offer
from officorama.buero.domain.offices import nearest
from officorama.buero.domain.readings import Checkout, Condition, Person, Relief
from officorama.git.domain.repository import Worktree
from officorama.shared.language import Sentence, sentence
from officorama.steuerung.domain.models import ModelChoice
from officorama.team.domain.team import Role

_HAS_ONE = (HandoverStand.WRITTEN, HandoverStand.NONE)


class NotRelievableError(Exception):
    """Ob sie übergeben hat, könnte das Büro nicht prüfen."""


class AlreadyAskedError(Exception):
    """Sie übergibt schon."""


class NotAskedError(Exception):
    """Niemand hat sie um eine Übergabe gebeten, oder der Nutzer hat abgebrochen."""


class AlreadyRelievedError(Exception):
    """Für sie macht schon eine frische Sitzung weiter."""


class NotReadyError(Exception):
    """Es fehlt noch etwas."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


class Stage(StrEnum):
    WAITING = "wartet"
    READY = "bereit"
    RELIEVED = "abgeloest"


@dataclass(frozen=True, slots=True)
class Progress:
    stage: Stage
    since: datetime
    model: ModelChoice
    """Damit startet die frische Sitzung."""
    missing: tuple[Sentence, ...] = ()
    hint: Sentence | None = None
    """Das hält nichts auf, der Nutzer sollte es aber wissen."""
    folder: str | None = None
    """Der Worktree, in dem sie arbeitet; `None` im Hauptordner."""


def is_relievable(person: Person, handover: Handover | None, offers: Iterable[Offer]) -> bool:
    """Nur mit einer Rolle, die das Büro startet und deren Übergabe es kennt."""
    startable = any(person.role == offer.role for offer in offers)
    return startable and handover is not None and handover.stand in _HAS_ONE


def progress_of(
    person: Person,
    people: Sequence[Person],
    handover: Handover | None,
    checkout: Checkout | None,
    roles: Sequence[Role],
    model: ModelChoice,
    board: Tally | None = None,
) -> Progress | None:
    """`people` sind die des Büros, `roles` die Rollen seines Teams mit ihren Ordnern."""
    relief = person.relief
    if relief is None:
        return None
    here = worktree_of(person, checkout)
    folder = str(PureWindowsPath(here.folder)) if here and not here.main else None
    if relief.relieved:
        hint = sentence("relief.keep_worktree", worktree=here.name) if here and folder else None
        return Progress(Stage.RELIEVED, relief.relieved, model, hint=hint, folder=folder)
    mine, others = changes(person, relief.role, people, checkout, roles)
    missing = [
        *_not_done(person, relief),
        *_not_handed_over(person, handover, checkout),
        # Ihre Karten gehen an die frische Sitzung. Die weiß sonst nicht, wie weit sie sind.
        *(
            sentence("relief.card_without_handover", number=str(number))
            for number in without_handover(person, board)
        ),
        *_old_at_cards(person, relief, board),
        *([uncommitted(person.name, here, mine)] if here and mine else []),
    ]
    return Progress(
        Stage.WAITING if missing else Stage.READY,
        relief.asked,
        model,
        tuple(missing),
        sentence("relief.changes_of_others", count=others) if others else None,
        folder,
    )


def _not_done(person: Person, relief: Relief) -> Iterator[Sentence]:
    if person.condition is Condition.AWAY:
        return  # Mehr kommt von ihr nicht. Was fehlt, sagt Git.
    letter = next((each for each in person.letters if each.id == relief.letter), None)
    if letter and letter.delivered is None:
        yield sentence("relief.not_delivered")
    if reason := unfinished(person):
        yield reason
    elif (heard := letter.delivered if letter else relief.asked) and person.since <= heard:
        # Frei war sie schon vorher. Erst danach zählt, dass sie es ist.
        yield sentence("relief.not_begun", name=person.name)


def _not_handed_over(
    person: Person, handover: Handover | None, checkout: Checkout | None
) -> Iterator[Sentence]:
    if handover is None or checkout is None or handover.stand not in _HAS_ONE:
        yield sentence("relief.no_answer_from_git")
        return
    if handover.stand is HandoverStand.NONE:
        yield sentence("relief.no_handover")
    elif handover.commits_since:
        yield sentence("relief.old_handover", count=handover.commits_since)
    if unfinished(person) is None and person.since > checkout.repository.asked:
        yield sentence("closing.person_unchecked", name=person.name)


def _old_at_cards(person: Person, relief: Relief, board: Tally | None) -> Iterator[Sentence]:
    """Bei mehreren Karten verdeckte die neueste Übergabe sonst eine alte an einer anderen."""
    if person.condition is Condition.AWAY:
        return  # Eine neuere kommt nicht mehr.
    for card in board.held if board else ():
        if card.by.id == person.id and card.handed and card.handed < relief.asked:
            yield sentence("relief.card_old_handover", number=str(card.number))


def worktree_of(person: Person, checkout: Checkout | None) -> Worktree | None:
    worktrees = checkout.repository.worktrees if checkout else ()
    return nearest(person.folder, worktrees, lambda place: place.folder)


def works_alone(person: Person, people: Iterable[Person], checkout: Checkout | None) -> bool:
    """Ob in ihrem Ordner sonst niemand arbeitet."""
    here = worktree_of(person, checkout)
    others = (each for each in people if each.id != person.id and is_working_there(each))
    return all(worktree_of(each, checkout) != here for each in others)


def changes(
    person: Person,
    role: str,
    people: Iterable[Person],
    checkout: Checkout | None,
    roles: Iterable[Role],
) -> tuple[int, int]:
    """Was in ihrem Ordner noch nicht committet ist: von ihr, und was auch von anderen sein kann.

    Arbeitet dort sonst niemand, ist alles von ihr. Sonst sicher nur, was im Ordner ihrer Rolle
    liegt: Auf fremde Arbeit darf niemand warten.
    """
    here = worktree_of(person, checkout)
    if here is None:
        return 0, 0
    if works_alone(person, people, checkout):
        return here.changed, 0
    own = [f"{each.folder}/" for each in roles if each.name.casefold() == role.casefold()]
    mine = sum(any(touches((path,), folder) for folder in own) for path in here.docs)
    return mine, here.changed - mine
