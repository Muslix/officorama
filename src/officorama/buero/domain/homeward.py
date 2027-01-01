"""Wie weit jemand mit dem Feierabend ist, was noch fehlt und ob er gehen kann.

Alles kommt aus dem Stand, das meiste aus der Feierabend-Ampel (docs/adr/0049-feierabend.md). Die
deutschen Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.board.domain.handing_over import Handed
from officorama.board.domain.tally import Tally
from officorama.buero.domain.alarms import torn
from officorama.buero.domain.closing import UNKNOWN_CLOSING, uncommitted, unfinished, unpushed
from officorama.buero.domain.evening import Evening, Told
from officorama.buero.domain.events import USER
from officorama.buero.domain.freshening import WHY
from officorama.buero.domain.handovers import Handover
from officorama.buero.domain.readings import Checkouts, Closing, Condition, Limits, Office, Person
from officorama.buero.domain.relieving import changes, works_alone, worktree_of
from officorama.shared.language import Sentence, sentence
from officorama.shared.roles import is_lead
from officorama.steuerung.domain.clearing import Outcome
from officorama.team.domain.team import Role

PATIENCE = timedelta(seconds=90)
"""So lange kann es dauern, bis eine Sitzung zu Ende ist und das Büro davon erfährt, oder bis bei
der Leitung ankommt, was ihr jemand zum Schluss schrieb."""
TRIES = 3
"""So oft versucht es das Büro von selbst. Danach muss der Nutzer nachsehen."""

_BLOCKED = {
    "closing.wants_answer",
    "closing.wants_approval",
    "closing.wants_terminal",
    "closing.on_hold",
}
"""Das geht ohne den Nutzer nicht weiter."""
ABOUT_HANDOVER = {
    "closing.card_without_handover",
    "closing.no_handover",
    "evening.card_old_handover",
    "evening.no_handover",
}
_UNCOMMITTED = {"closing.uncommitted_main", "closing.uncommitted_worktree"}
_UNPUSHED = {"closing.unpushed_main", "closing.unpushed_worktree"}
_UNFINISHED_REPLY = {"relief.not_begun", "fresh.helper_works", "fresh.letter_waits"}
_WAITS_FOR_OTHERS = sentence("evening.waits_for_others")


class Stage(StrEnum):
    FINISHING = "macht_fertig"
    HANDING_OVER = "schreibt_uebergabe"
    """Alles andere ist gesichert."""
    READY = "fertig"
    LEAVING = "geht"
    HOME = "zu_hause"
    WITHOUT = "ohne"


_BUSY = (Stage.FINISHING, Stage.HANDING_OVER)


@dataclass(frozen=True, slots=True)
class Leaving:
    """Das Büro hat ihre Sitzung gebeten zu enden."""

    order: str
    at: datetime
    tries: int = 1
    understood: bool = False
    """Der Nutzer weiß schon, dass sie nicht geht."""


@dataclass(frozen=True, slots=True)
class Homeward:
    stage: Stage | None = None
    """`None`, wenn für sie kein Feierabend gilt."""
    missing: tuple[Sentence, ...] = ()
    handed: bool = False
    """Es gibt eine Übergabe von ihr, oder sie hat noch gar nichts getan."""
    unclear: tuple[Sentence, ...] = ()
    """Uncommittetes und Ungepushtes in ihrem Ordner, von dem niemand weiß, ob es ihres ist."""
    holds: Sentence | None = None
    """Darauf wartet der Feierabend, und nur der Nutzer kann etwas tun."""
    until: datetime | None = None
    late: bool = False
    by_hand: bool = False
    """Nur der Nutzer kann ihre Sitzung beenden."""
    leaving: bool = False
    failed: Sentence | None = None
    """Warum sie noch da ist, obwohl sie gehen sollte."""
    torn: str | Sentence | None = None
    """Woran ihre Arbeit abriss, etwa am Limit."""


@dataclass(frozen=True, slots=True)
class Surroundings:
    """Was für alle im Büro gleich ist."""

    office: Office
    people: Sequence[Person]
    checkouts: Checkouts
    roles: Sequence[Role]
    board: Tally | None
    """`None`, wo keines gilt."""
    handed: Sequence[Handed] | None
    """Wer wann übergeben hat; `None`, solange das Board nie gelesen wurde."""
    limits: Limits | None
    now: datetime


def homeward(
    around: Surroundings,
    obstacles: Mapping[str, Sequence[Sentence]],
    handovers: Mapping[str, Handover | None],
    helped: Collection[str],
    leavings: Mapping[str, Leaving],
) -> dict[str, Homeward]:
    """Je Person. `obstacles` nennt die Ampel, `helped` sind die, für die ein Helfer arbeitet."""
    evening = around.office.evening
    found: dict[str, Homeward] = {}
    for person in around.people:
        told = evening.told.get(person.id) if evening else None
        reasons, handover = obstacles.get(person.id, ()), handovers.get(person.id)
        if person.condition is Condition.AWAY:
            if told:
                found[person.id] = _at_home(person, told, around, reasons, handover)
            continue
        found[person.id] = _present(
            person, around, reasons, handover, leavings.get(person.id), helped=person.id in helped
        )
    if evening:
        for person in around.people:
            if person.id in found and (told := evening.told.get(person.id)):
                found[person.id] = _in_evening(person, told, evening.sends_home, around, found)
    return found


def everyone_gone(evening: Evening, people: Iterable[Person]) -> bool:
    """Alle, auf die jemand wartet. Wer gar nicht mehr im Stand ist, ist auch gegangen."""
    here = {each.id for each in people if each.condition is not Condition.AWAY}
    return all(told.without or person not in here for person, told in evening.told.items())


def everyone_ready(evening: Evening, ways: Mapping[str, Homeward | None]) -> bool:
    """Ob das Meeting beginnen kann: Jeder, auf den jemand wartet, hat übergeben oder ist weg."""
    waited_for = [ways.get(person) for person, told in evening.told.items() if not told.without]
    return all(way is None or way.stage in (Stage.READY, Stage.HOME) for way in waited_for)


def has_answered(person: Person, found: Homeward | None) -> bool:
    """Ob sie mit dem fertig ist, was ihr zuletzt jemand schrieb."""
    if person.condition is not Condition.FREE or person.model is None or found is None:
        return False
    return not _UNFINISHED_REPLY & {each.key for each in found.missing}


def goes_home(found: Homeward) -> bool:
    """Ohne Knopfdruck, wenn der Nutzer es so wollte."""
    return found.stage is Stage.READY and found.holds is None


def is_known(closing: Closing) -> bool:
    """Ob die Ampel alles lesen konnte, worauf sie sich stützt."""
    return not set(UNKNOWN_CLOSING.obstacles) & set(closing.obstacles)


def _present(
    person: Person,
    around: Surroundings,
    obstacles: Sequence[Sentence],
    handover: Handover | None,
    leaving: Leaving | None,
    *,
    helped: bool,
) -> Homeward:
    """Was für sie auch ohne Feierabend gilt."""
    office, evening = around.office, around.office.evening
    told = evening.told.get(person.id) if evening else None
    broken = torn(person, around.limits, around.now)
    stopped = sentence("evening.torn", why=broken.text) if broken else None
    handed, unwritten = _handed_over(person, told, handover, around, obstacles)
    missing = [
        *obstacles,
        *_not_settled(person, told, helped=helped),
        *([stopped] if stopped else []),
        *unwritten,
    ]
    checkout = around.checkouts.get(office.id)
    here = worktree_of(person, checkout)
    mine, others = changes(person, person.role or "", around.people, checkout, around.roles)
    if here and mine and not any(each.key in _UNCOMMITTED for each in missing):
        missing.append(uncommitted(person.name, here, mine))
    unclear = [sentence("relief.changes_of_others", count=others)] if others else []
    # Was im Hauptordner nicht gepusht ist, gehört in der Ampel dem Team, also sonst niemandem.
    if here and here.unpushed and not any(each.key in _UNPUSHED for each in missing):
        if works_alone(person, around.people, checkout):
            missing.append(unpushed(person.name, here))
        else:
            unclear.append(sentence("evening.unpushed_of_others", count=here.unpushed))
    if office.id not in around.checkouts:
        missing.append(sentence("closing.office_unchecked", office=office.name))
    if around.handed is None:
        missing.append(sentence("closing.unknown"))
    goes, failed = _on_the_way(person, leaving, around.now)
    hears = person.mailbox is not None and not person.mute
    holds = failed if leaving and leaving.tries >= TRIES else None
    return Homeward(
        missing=tuple(missing),
        handed=handed,
        unclear=tuple(unclear),
        holds=stopped or holds,
        by_hand=not (hears and person.terminal and person.terminal.leaves),
        leaving=goes,
        failed=failed,
        torn=broken.text if broken else None,
    )


def _at_home(
    person: Person,
    told: Told,
    around: Surroundings,
    obstacles: Sequence[Sentence],
    handover: Handover | None,
) -> Homeward:
    handed, unwritten = _handed_over(person, told, handover, around, obstacles)
    return Homeward(Stage.HOME, (*obstacles, *unwritten), handed)


def _in_evening(
    person: Person, told: Told, home: bool, around: Surroundings, others: Mapping[str, Homeward]
) -> Homeward:
    found = others[person.id]
    if found.stage is Stage.HOME:
        return found
    if told.without:
        return replace(found, stage=Stage.WITHOUT, holds=None)
    held = around.office.evening and around.office.evening.meeting
    if held and held.hired and person.id == held.examiner:
        # Wer nur das Meeting leitet, ändert nichts: Was im Ordner liegt, ist von anderen.
        found = replace(found, unclear=())
    found = _staged(person, told, found, home, around.now)
    if found.stage is not Stage.READY or not is_lead(person.role):
        return found
    if any(_still_coming(each, home, around, others) for each in around.people):
        # Bis dahin führt sie zusammen, was die anderen fertig machen.
        return replace(found, stage=Stage.FINISHING, missing=(_WAITS_FOR_OTHERS,), late=False)
    return found


def _staged(person: Person, told: Told, found: Homeward, home: bool, now: datetime) -> Homeward:
    reason = unfinished(person)
    holds = reason if reason and reason.key in _BLOCKED else found.holds
    if found.leaving:
        return replace(found, stage=Stage.LEAVING, until=told.until)
    if not found.missing:
        if home and holds is None:
            by_hand = sentence("evening.by_hand") if found.by_hand else None
            holds = by_hand or next(iter(found.unclear), None)
        return replace(found, stage=Stage.READY, holds=holds, until=told.until)
    rest = {each.key for each in found.missing if each != reason}
    writes = bool(rest) and rest <= ABOUT_HANDOVER and holds is None
    stage = Stage.HANDING_OVER if writes else Stage.FINISHING
    return replace(found, stage=stage, holds=holds, until=told.until, late=now > told.until)


def _still_coming(
    person: Person, home: bool, around: Surroundings, others: Mapping[str, Homeward]
) -> bool:
    """Ob die Leitung von ihr noch etwas zu erwarten hat."""
    evening = around.office.evening
    told = evening.told.get(person.id) if evening else None
    if is_lead(person.role) or told is None or told.without:
        return False
    if person.condition is Condition.AWAY:
        return around.now - person.since < PATIENCE
    found = _staged(person, told, others[person.id], home, around.now)
    return found.stage in (*_BUSY, Stage.LEAVING) or (home and found.holds is None)


def _not_settled(person: Person, told: Told | None, *, helped: bool) -> Iterator[Sentence]:
    # Ein Hinweis weckt niemanden. Bliebe sie dafür da, wartete sie für immer.
    letters = [letter for letter in person.letters if not letter.quiet]
    if unfinished(person) is None:
        if any(letter.delivered and person.since <= letter.delivered for letter in letters):
            # Frei war sie schon vorher. Der Stand weiß nur noch nicht, dass sie wieder arbeitet.
            yield sentence("relief.not_begun", name=person.name)
        elif helped:
            yield sentence("fresh.helper_works")
    if (told and told.unsent) or any(letter.delivered is None for letter in letters):
        yield sentence("fresh.letter_waits")


def _handed_over(
    person: Person,
    told: Told | None,
    handover: Handover | None,
    around: Surroundings,
    obstacles: Iterable[Sentence],
) -> tuple[bool, tuple[Sentence, ...]]:
    """Ob es eine Übergabe gibt, und was daran fehlt. Was die Ampel sagt, kommt nicht zweimal."""
    times = [each.at for each in around.handed or () if each.by.id == person.id]
    if handover and handover.written:
        times.append(handover.written)
    latest = max(times, default=None)
    if any(each.key in ABOUT_HANDOVER for each in obstacles):
        return latest is not None, ()
    asked = told.asked if told and told.text else None
    # Wer seit seinem Start noch nichts getan hat, hat auch nichts zu übergeben.
    handed = latest is not None or (asked is None and person.model is None)
    if around.handed is None:
        return handed, ()  # Ob eine dasteht, weiß noch niemand.
    if asked and person.condition is not Condition.AWAY:
        held = around.board.held if around.board else ()
        old = [
            sentence("evening.card_old_handover", number=str(card.number))
            for card in held
            if card.by.id == person.id and card.handed and card.handed < asked
        ]
        if old:
            return True, tuple(old)
    if not handed or (asked and latest and latest < asked):
        return handed, (sentence("evening.no_handover"),)
    if asked is None and latest and is_lead(person.role) and _user_wrote(person, latest):
        return True, (sentence("fresh.lead_old_handover"),)
    return True, ()


def _user_wrote(person: Person, since: datetime) -> bool:
    return any(each.at > since and each.sender == USER for each in person.messages)


def _on_the_way(
    person: Person, leaving: Leaving | None, now: datetime
) -> tuple[bool, Sentence | None]:
    if leaving is None:
        return False, None
    left = person.left if person.left and person.left.id == leaving.order else None
    if now - leaving.at < PATIENCE and (left is None or left.outcome is Outcome.DONE):
        return True, None
    why = WHY.get(left.outcome) if left else None
    return False, why or sentence("evening.why_nothing")
