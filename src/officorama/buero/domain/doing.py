"""Was zeigt die Person? Aus der Sitzungsliste und dem Protokoll wird ein Zustand.

Es gilt, wer es am besten weiß: erst die Hooks, dann die Sitzungsliste, dann das Protokoll
(docs/adr/0009). Aus Stille schließen wir nie auf „wartet auf dich“: Ein langer Test in Godot sähe
genauso aus.
"""

from dataclasses import dataclass, replace
from datetime import datetime

from officorama.buero.domain.readings import Activity, Condition, Pause
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.activity import Activity as Observed
from officorama.sitzungen.domain.journal import Work
from officorama.sitzungen.domain.session import Session, Status
from officorama.sitzungen.domain.tools import LONGEST_SENTENCE, shorten
from officorama.steuerung.domain.inquiry import Inquiry
from officorama.steuerung.domain.post import Asks, Mailbox

_APPROVALS = frozenset({"permission prompt", "sandbox request", "worker request"})
"""`waitingFor`, wenn es um eine Freigabe geht; sonst ist es `input needed` oder `dialog open`."""
ON_HOLD = sentence("doing.on_hold")
THINKS = sentence("doing.thinks")
_LONGEST_STOPPING, _LONGEST_APPROVAL = LONGEST_SENTENCE - 10, LONGEST_SENTENCE - 24
"""So viel Platz bleibt neben „Hält an …“ und „Braucht deine Freigabe:“ für das, was sie tut."""


@dataclass(frozen=True, slots=True)
class Doing:
    condition: Condition
    activity: Activity = Activity.NOTHING
    sentence: str | Sentence = ""
    needs_approval: bool = False
    since: datetime | None = None
    """Seit wann, soweit es irgendwo steht."""
    pause: Pause | None = None
    inquiry: Inquiry | None = None
    """Diese Rückfrage lässt sich auch im Büro beantworten."""


def doing(session: Session, work: Work, mailbox: Mailbox | None = None) -> Doing:
    work = _of_this_process(session, work)
    does = _without_hooks(session, work)
    if mailbox is None:
        return does
    if stopped := _stopped_since(mailbox, does, session):
        return Doing(Condition.ON_HOLD, sentence=ON_HOLD, since=stopped, pause=Pause.STOPPED)
    pause = Pause.STOPPING if mailbox.hold else None
    if (inquiry := mailbox.inquiry) and _is_open(session, inquiry):
        asks = shorten(inquiry.questions[0].text)
        waiting = Condition.WAITING_FOR_USER
        return Doing(waiting, sentence=asks, since=inquiry.at, pause=pause, inquiry=inquiry)
    if mailbox.asks and _still_asks(session, mailbox):
        waits = _waiting(work, approval=mailbox.asks is Asks.APPROVAL)
        return replace(waits, since=mailbox.asked, pause=pause)
    if pause and does.condition is Condition.WORKING:
        does = replace(does, sentence=stopping(does.sentence))
    return replace(does, pause=pause)


def stopping(does: str | Sentence) -> Sentence:
    return sentence("doing.stopping", does=_fitting(does, _LONGEST_STOPPING))


def _fitting(does: str | Sentence, longest: int) -> str | Sentence:
    return shorten(does, longest) if isinstance(does, str) else does


def _stopped_since(mailbox: Mailbox, does: Doing, session: Session) -> datetime | None:
    """Seit wann sie bei „Hold“ wirklich nichts mehr tut; `None`, solange noch etwas läuft.

    Die Marke `frei` allein genügt nicht: Der Zug ist zu Ende, aber ein Befehl im Hintergrund oder
    ein Helfer rechnet vielleicht noch.
    """
    if mailbox.hold is None:
        return None
    if mailbox.halted:
        return mailbox.halted
    if not mailbox.free or does.condition is not Condition.FREE:
        return None
    # Wer nichts tat, hält schon mit dem Knopfdruck. Sonst zählt, wann das Letzte fertig war.
    return max(filter(None, (mailbox.hold, does.since, _updated(session))))


def _is_open(session: Session, inquiry: Inquiry) -> bool:
    """Der Hook nimmt sie selbst zurück. Nur wenn ihn etwas daran hinderte, weiß es die Liste
    besser: Wer frei ist, fragt nichts mehr."""
    return session.status is not Status.IDLE or inquiry.at >= session.updated


def _still_asks(session: Session, mailbox: Mailbox) -> bool:
    """Nach der Antwort im Terminal meldet sich der Hook erst, wenn das Werkzeug fertig ist. Dass es
    weitergeht, steht vorher schon in der Sitzungsliste."""
    asked = mailbox.asked
    return session.status is Status.WAITING or asked is None or asked >= session.updated


def _without_hooks(session: Session, work: Work) -> Doing:
    waiting = session.status is Status.WAITING
    if waiting or (work.question and session.status is not Status.IDLE):
        approval = session.waiting_for in _APPROVALS
        does = _waiting(work, approval)
        return does if work.question else replace(does, since=_updated(session))
    if not _is_working(session, work):
        # Steht das Ende des Zuges auch im Protokoll, ist dessen Zeit die genaue.
        ended = None if work.working else work.since
        return Doing(Condition.FREE, since=ended or _updated(session))
    if not work.working:
        does = sentence("doing.runs_command") if session.status is Status.SHELL else THINKS
        return Doing(Condition.WORKING, Activity.THINKING, does, since=_updated(session))
    return Doing(
        Condition.WORKING, Activity(work.activity), work.sentence or THINKS, since=work.since
    )


def _of_this_process(session: Session, work: Work) -> Work:
    """Wurde eine Sitzung mitten im Zug beendet und später fortgesetzt, steht er noch offen da."""
    if work.since and session.began and work.since < session.began:
        return replace(
            work, working=False, helpers=False, question=None, activity=Observed.NOTHING,
            sentence="", since=None,
        )  # fmt: skip
    return work


def _is_working(session: Session, work: Work) -> bool:
    match session.status:
        case Status.IDLE:
            return work.helpers  # Ihr Zug ist zu Ende, ihre Arbeit nicht.
        case None:
            return work.working
        case _:
            return True


def _waiting(work: Work, approval: bool) -> Doing:
    if work.question:
        return Doing(Condition.WAITING_FOR_USER, sentence=work.question, since=work.since)
    if not approval:
        return Doing(Condition.WAITING_FOR_USER, sentence=sentence("doing.waits_in_terminal"))
    wants = (
        sentence("doing.wants_approval_for", does=_fitting(work.sentence, _LONGEST_APPROVAL))
        if work.sentence
        else sentence("doing.wants_approval")
    )
    return Doing(Condition.WAITING_FOR_USER, sentence=wants, needs_approval=True)


def _updated(session: Session) -> datetime | None:
    return session.updated if session.updated_ms else None
