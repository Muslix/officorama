"""Nach der Karte mit leerem Kontext weitermachen: ob es geht, was fehlt und was daraus wurde.

Alles kommt aus dem Stand, gemerkt wird nur, was das Büro tat (docs/adr/0042). Die deutschen Werte
stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.board.domain.actors import Actor
from officorama.board.domain.finishing import Coming, Finished
from officorama.board.domain.handing_over import shared_files
from officorama.board.domain.tally import Tally
from officorama.buero.domain.closing import uncommitted, unfinished
from officorama.buero.domain.events import USER
from officorama.buero.domain.freshness import Mode
from officorama.buero.domain.helpers import Helper
from officorama.buero.domain.readings import Checkouts, Condition, Fresh, Office, Person
from officorama.buero.domain.relieving import changes, worktree_of
from officorama.shared.language import Sentence, sentence
from officorama.shared.roles import is_examiner, is_lead
from officorama.sitzungen.domain.helper import Stage as HelperStage
from officorama.steuerung.domain.clearing import Cleared, Outcome
from officorama.team.domain.team import Role

PATIENCE = timedelta(seconds=60)
"""So lange kann es dauern, bis der Kontext leer ist und das Büro davon erfährt."""
GOES_FIRST = timedelta(minutes=2)
"""So lange wartet „Nächste Aufgabe von selbst“ auf das, was dazu noch fehlt, etwa bis Git
nachgesehen hat. Danach bekommt sie die Karte im selben Gespräch."""


class NotFreshableError(Exception):
    """Sie ist nicht so weit, oder das Büro kann ihren Kontext nicht leeren."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


class Stage(StrEnum):
    WAITING = "wartet"
    READY = "bereit"
    BY_HAND = "von_hand"
    """Nur der Nutzer kann dort `/clear` tippen."""
    RUNNING = "laeuft"
    FAILED = "gescheitert"
    FRESH = "frisch"
    WENT_ON = "weiter"
    """Im selben Gespräch."""


@dataclass(frozen=True, slots=True)
class Freshness:
    stage: Stage
    card: int | None = None
    """Diese hat sie abgegeben; `None` bei der Leitung."""
    submitted: datetime | None = None
    next: int | None = None
    """Diese könnte sie gleich nehmen. Wurde sie schon geweckt, die von damals."""
    missing: tuple[Sentence, ...] = ()
    unclear: Sentence | None = None
    """Uncommittetes in ihrem Ordner, von dem niemand weiß, ob es ihres ist."""
    keep: Sentence | None = None
    """Warum ihr der alte Kontext noch nützt."""
    why: Sentence | None = None
    """Warum das Leeren nicht gelang."""
    at: datetime | None = None
    """Wann das Büro sie weitermachen ließ."""
    tokens: int | None = None
    """So voll war ihr Kontext da."""
    earlier: str | None = None
    """Das Gespräch davor, wenn sie es noch hat."""


WHY: Mapping[Outcome, Sentence] = {
    Outcome.LATE: sentence("fresh.why_late"),
    Outcome.OTHER: sentence("fresh.why_other"),
    Outcome.BUSY: sentence("fresh.why_busy"),
    Outcome.HELD: sentence("fresh.why_held"),
    Outcome.ASKING: sentence("fresh.why_asking"),
    Outcome.POST: sentence("fresh.why_post"),
    Outcome.DIALOG: sentence("fresh.why_dialog"),
    Outcome.TEXT: sentence("fresh.why_text"),
}


def freshness_of(
    person: Person,
    people: Sequence[Person],
    office: Office,
    checkouts: Checkouts,
    roles: Sequence[Role],
    board: Tally | None,
    now: datetime,
    helpers: Iterable[Helper] = (),
    stopped: Collection[int] = (),
) -> Freshness | None:
    """`people` sind die des Büros, `helpers` ihre. `None`, wenn es nichts zu sagen gibt. `stopped`
    sind Karten, mit denen sie gerade jemandem in die Quere käme."""
    helped = any(each.stage is HelperStage.WORKING for each in helpers)
    noted = person.fresh
    done = _finished(person, board)
    if person.condition is Condition.AWAY:
        # Nur noch der Weg zurück: Fortsetzen lässt sich auch das Gespräch davor.
        found = _noted(person, noted, now) if noted else None
        return found if found and found.earlier else None
    if office.freshness.mode is Mode.OFF or person.role is None:
        return None
    leads = is_lead(person.role)
    if noted and (leads or not done or noted.submitted == done.at):
        found = _noted(person, noted, now)
        if found.stage is Stage.FAILED:
            missing = tuple(
                _missing(person, people, office, checkouts, roles, board, done, helped=helped)
            )
            next_ = _next(person, board, done, stopped)
            return replace(
                found,
                missing=missing,
                unclear=_unclear(person, people, office, checkouts, roles),
                next=next_ and next_.number,
            )
        if not leads or found.stage is Stage.RUNNING or not _is_large(person, office):
            return found
    if not (done or (leads and _is_large(person, office))):
        return None
    next_ = _next(person, board, done, stopped)
    found = Freshness(
        Stage.READY,
        done and done.number,
        done and done.at,
        next_ and next_.number,
        tuple(_missing(person, people, office, checkouts, roles, board, done, helped=helped)),
        _unclear(person, people, office, checkouts, roles),
        None if leads else _keep(person, office, done, next_),
    )
    if not _clears(person):
        # Weiterschreiben kann er dort selbst. Zu sagen gibt es nur, wann `/clear` lohnt.
        ready = not found.missing and found.keep is None
        return replace(found, stage=Stage.BY_HAND) if ready else None
    return replace(found, stage=Stage.WAITING) if found.missing else found


def goes_alone(person: Person, office: Office, found: Freshness) -> bool:
    """Ohne Knopfdruck, wenn der Nutzer es eingeschaltet hat. Mit der Leitung spricht er, ohne
    nächste Karte gibt es nichts, wofür sich das Wecken lohnt, und ob Uncommittetes von ihr ist,
    kann nur er entscheiden."""
    return found.stage is Stage.READY and _may_go_alone(person, office, found)


def goes_first(person: Person, office: Office, found: Freshness | None, now: datetime) -> bool:
    """Gleich macht sie von selbst frisch weiter. Bekäme sie die Karte jetzt schon, bliebe ihr
    Kontext voll."""
    if found is None or not _may_go_alone(person, office, found):
        return False
    soon = found.stage is Stage.WAITING and now - person.since < GOES_FIRST
    return soon or found.stage is Stage.READY


def is_clearing(person: Person, now: datetime) -> bool:
    return person.fresh is not None and _noted(person, person.fresh, now).stage is Stage.RUNNING


def was_not_woken(person: Person, card: int, since: datetime, now: datetime) -> bool:
    """Diese Karte war seit `since` für sie bestimmt, aber das Leeren davor scheiterte."""
    noted = person.fresh
    if noted is None or noted.next != card or noted.at < since:
        return False
    if _noted(person, noted, now).stage is not Stage.FAILED:
        return False
    # Vielleicht hat das Skript geleert und geweckt, nur die Sitzungsliste weiß es noch nicht.
    outcome = _outcome(person, noted)
    return outcome is None or outcome.outcome is not Outcome.DONE


def _may_go_alone(person: Person, office: Office, found: Freshness) -> bool:
    return (
        office.freshness.mode is Mode.ALONE
        and office.evening is None  # Zum Feierabend fängt niemand mehr etwas an.
        and not is_lead(person.role)
        and found.next is not None
        and found.unclear is None
    )


def _finished(person: Person, board: Tally | None) -> Finished | None:
    """Die Karte, die sie zuletzt abgab, wenn sie gerade keine andere hat."""
    if board is None or any(card.by.id == person.id for card in board.held):
        return None
    return next((each for each in board.finished if each.by == person.id), None)


def _noted(person: Person, noted: Fresh, now: datetime) -> Freshness:
    done = Freshness(
        Stage.WENT_ON, noted.card, noted.submitted, noted.next, at=noted.at, tokens=noted.tokens
    )
    if noted.session is None:
        return done
    if person.all_sessions[-1] != noted.session:
        earlier = noted.session if noted.session in person.all_sessions else None
        return replace(done, stage=Stage.FRESH, earlier=earlier)
    outcome = _outcome(person, noted)
    # „Fertig“ und trotzdem dasselbe Gespräch: Die Sitzungsliste hinkt dem Startskript nach.
    if now - noted.at < PATIENCE and (outcome is None or outcome.outcome is Outcome.DONE):
        return replace(done, stage=Stage.RUNNING)
    why = WHY.get(outcome.outcome) if outcome else None
    return replace(done, stage=Stage.FAILED, why=why or sentence("fresh.why_nothing"))


def _outcome(person: Person, noted: Fresh) -> Cleared | None:
    return person.cleared if person.cleared and person.cleared.id == noted.order else None


def _clears(person: Person) -> bool:
    return person.mailbox is not None and person.terminal is not None and person.terminal.clears


def _is_large(person: Person, office: Office) -> bool:
    return person.context is not None and person.context.tokens >= office.freshness.small


def _missing(
    person: Person,
    people: Sequence[Person],
    office: Office,
    checkouts: Checkouts,
    roles: Sequence[Role],
    board: Tally | None,
    done: Finished | None,
    *,
    helped: bool,
) -> Iterator[Sentence]:
    """Was erst noch gesichert oder zu Ende sein muss."""
    letters = [letter for letter in person.letters if not letter.quiet]
    if reason := unfinished(person):
        yield reason
    elif any(letter.delivered and person.since <= letter.delivered for letter in letters):
        # Frei war sie schon vorher. Der Stand weiß nur noch nicht, dass sie wieder arbeitet.
        yield sentence("relief.not_begun", name=person.name)
    elif helped:
        # Codex kann losgelöst laufen. Dann steht ihre eigene Sitzung schon als frei da.
        yield sentence("fresh.helper_works")
    if any(letter.delivered is None for letter in letters):
        yield sentence("fresh.letter_waits")
    for asked in board.asked if board else ():
        if asked.by == person.id:
            yield sentence("fresh.question_open", number=str(asked.number))
    yield from _not_handed_over(person, board, done)
    yield from _in_git(person, people, office, checkouts, roles)
    if person.context is None:
        yield sentence("fresh.context_unknown")


def _not_handed_over(
    person: Person, board: Tally | None, done: Finished | None
) -> Iterator[Sentence]:
    if done:
        if not done.handed:
            yield sentence("fresh.no_handover", number=str(done.number))
        return
    # Die Leitung baut nicht. Bei ihr zählt, dass nach der Übergabe niemand mehr mit ihr sprach.
    handed = (
        max((each.at for each in board.handed if each.by.id == person.id), default=None)
        if board
        else None
    )
    if handed is None:
        yield sentence("fresh.lead_no_handover")
    elif any(message.at > handed and message.sender == USER for message in person.messages):
        yield sentence("fresh.lead_old_handover")


def _in_git(
    person: Person,
    people: Sequence[Person],
    office: Office,
    checkouts: Checkouts,
    roles: Iterable[Role],
) -> Iterator[Sentence]:
    if office.id not in checkouts:
        yield sentence("closing.office_unchecked", office=office.name)
        return
    checkout = checkouts[office.id]
    if checkout is None:
        return  # Ohne Git gibt es nichts zu committen.
    if unfinished(person) is None and person.since > checkout.repository.asked:
        yield sentence("closing.person_unchecked", name=person.name)
    here = worktree_of(person, checkout)
    mine, _ = changes(person, person.role or "", people, checkout, roles)
    if here and mine:
        yield uncommitted(person.name, here, mine)


def _unclear(
    person: Person,
    people: Sequence[Person],
    office: Office,
    checkouts: Checkouts,
    roles: Iterable[Role],
) -> Sentence | None:
    _, others = changes(person, person.role or "", people, checkouts.get(office.id), roles)
    return sentence("relief.changes_of_others", count=others) if others else None


def _next(
    person: Person, board: Tally | None, done: Finished | None, stopped: Collection[int]
) -> Coming | None:
    """Was für sie bereitliegt, zuerst, was von ihr zurückkam. Was schon zu jemand anderem
    unterwegs ist, das zählt nicht: Nie arbeiten zwei an derselben Karte."""
    if board is None or is_examiner(person.role):
        return None  # Der Prüfer bekommt nie von selbst eine (ADR 0064).
    me = Actor(person.id, person.name, person.role)
    away = {out.number for out in board.dispatch.out if out.to.id != person.id} | {*stopped}
    mine = [card for card in board.coming if card.meant_for.means(me) and card.number not in away]
    back = (card for card in mine if done and card.number == done.number)
    return next(back, mine[0] if mine else None)


def _keep(
    person: Person, office: Office, done: Finished | None, next_: Coming | None
) -> Sentence | None:
    if done and next_:
        if next_.number == done.number:
            return sentence("fresh.keep_returned", number=str(done.number))
        if shared_files(next_.files, done.files):
            return sentence("fresh.keep_files", number=str(next_.number))
    if person.context and not _is_large(person, office):
        return sentence("fresh.keep_small", thousands=person.context.tokens // 1000)
    return None
