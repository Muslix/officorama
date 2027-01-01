"""Den Tagesabschluss aus dem Stand zusammenstellen."""

from collections.abc import Sequence
from datetime import datetime

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import NO_CARD, latest_of_role
from officorama.board.domain.history import Entry
from officorama.buero.domain.day_end import DayEnd, Ran, Step, day_of
from officorama.buero.domain.evening import Evening, MeetingStage
from officorama.buero.domain.homeward import ABOUT_HANDOVER, Stage
from officorama.buero.domain.readings import Obstacle
from officorama.buero.domain.state import Member, NoticeKind, OfficeState, State
from officorama.shared.language import Say, in_words
from officorama.steuerung.domain.models import ModelChoice
from officorama.team.domain.handover import next_step

LONGEST_STEP = 600
"""So viel steht je Person da. Alles steht in ihrer Übergabe."""
_ASKS = (
    NoticeKind.QUESTION,
    NoticeKind.APPROVAL,
    NoticeKind.TASK,
    NoticeKind.TERMINAL,
    NoticeKind.RULE,
)
_GONE = (Stage.HOME, Stage.WITHOUT)
_DONE = (Stage.READY, Stage.LEAVING, *_GONE)
"""Wollte der Nutzer, dass alle bleiben, genügt es, fertig zu sein."""


def ended(
    state: State,
    place: OfficeState,
    evening: Evening,
    handovers: Sequence[Entry],
    say: Say,
) -> DayEnd:
    """Was im Stand steht; `done` und `spent` kommen aus dem Verlauf dazu."""
    meeting, team = evening.meeting, place.team
    held = meeting is not None and meeting.stage is MeetingStage.HELD
    those = [each for each in place.members if each.person.id in evening.told]
    names = {each.office.id: each.office.name for each in state.offices}
    several = len(names) > 1
    enough = _GONE if evening.sends_home else _DONE

    def running(obstacle: Obstacle) -> str:
        where = names.get(obstacle.office or "")
        return f"{where}: {say(obstacle.reason)}" if several and where else say(obstacle.reason)

    return DayEnd(
        day=day_of(evening.begun),
        begun=evening.begun,
        at=state.at,
        complete=not (meeting and meeting.is_open)
        and all(each.homeward is not None and each.homeward.stage in enough for each in those),
        steps=tuple(
            _step(
                each,
                handovers,
                chosen=place.office.models.of(each.person.role),
                hired=_is_hired(each, evening),
                asked=_asked(each, evening),
            )
            for each in those
        ),
        questions=tuple(
            in_words(notice.text, say)
            for notice in state.for_you
            if notice.office == place.office.id
            and notice.kind in _ASKS
            and not (notice.proposal and notice.proposal.by_lead)
        ),
        meeting=meeting and meeting.stage,
        change=team.review.change if held and team and team.review else "",
        why=meeting.why if meeting else "",
        ready=state.closing.ready,
        running=tuple(running(each) for each in state.closing.obstacles),
    )


def _is_hired(member: Member, evening: Evening) -> bool:
    meeting = evening.meeting
    return meeting is not None and meeting.hired and meeting.examiner == member.person.id


def _asked(member: Member, evening: Evening) -> bool:
    return evening.told[member.person.id].text != ""


def _step(
    member: Member,
    handovers: Sequence[Entry],
    *,
    chosen: ModelChoice,
    hired: bool,
    asked: bool,
) -> Step:
    person, way = member.person, member.homeward
    used = person.model
    found = _written(member, handovers)
    text, written = found or ("", None)
    task = member.assignment
    missing = {each.key for each in way.missing} if way else set[str]()
    owes = bool(missing & ABOUT_HANDOVER) or (found is None and asked)
    return Step(
        person.id,
        person.name,
        person.role,
        # Ohne Nummer ist es nur der Titel des Gesprächs.
        f"{task.number} {task.title}" if task and task.number else "",
        _cut(text),
        written,
        owes,
        hired,
        Ran(used.name, used.effort) if used else None,
        Ran(chosen.model, chosen.effort),
    )


def _written(member: Member, handovers: Sequence[Entry]) -> tuple[str, datetime] | None:
    """Ihre neueste Übergabe."""
    person = member.person
    actor = Actor(person.id, person.name, person.role)
    own = [each for each in handovers if each.who.id == person.id and each.number != NO_CARD]
    if role := latest_of_role(actor, handovers):
        own.append(role)
    if not own:
        return None
    latest = max(own, key=lambda each: each.at)
    # Es ist freier Text. Nennt er keinen Schritt, hilft er trotzdem weiter.
    return next_step(latest.text) or " ".join(latest.text.split()), latest.at


def _cut(text: str) -> str:
    return text if len(text) <= LONGEST_STEP else text[: LONGEST_STEP - 1] + "…"
