"""Woran sich erkennen lässt, ob bei jemandem etwas schiefläuft. Auf der Seite steht das nicht."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.sitzungen.domain.events import Ending
from officorama.sitzungen.domain.failing import Loop
from officorama.sitzungen.domain.journal import Heard, Work
from officorama.sitzungen.domain.session import Session, Status
from officorama.steuerung.domain.post import Mailbox

LATE = timedelta(seconds=10)
"""So spät steht ein Fehler höchstens im Protokoll, nachdem ihn der Hook gemeldet hat."""


@dataclass(frozen=True, slots=True)
class Broken:
    """Der letzte Zug endete mit einem Fehler statt mit einer Antwort."""

    at: datetime
    reason: str = ""
    """Die Meldung, wie sie im Protokoll steht."""
    code: str = ""
    """Die Art des Fehlers in den Worten von Claude Code, etwa `rate_limit`."""


@dataclass(frozen=True, slots=True)
class Signals:
    looked: datetime
    """Wann wir zuletzt nachgesehen haben."""
    heard: Heard
    in_turn: bool
    """Ein Zug läuft. Ein Befehl im Hintergrund oder ein Helfer allein zählt nicht."""
    loop: Loop | None = None
    broken: Broken | None = None


def signals(
    session: Session, work: Work, heard: Heard, mailbox: Mailbox | None, now: datetime
) -> Signals:
    """Was vor dem Start dieses Prozesses geschah, ist mit dem alten zu Ende gegangen."""

    def ours(at: datetime | None) -> bool:
        return at is not None and (session.began is None or at >= session.began)

    running = work.working and work.last_turn is None and session.status is not Status.IDLE
    return Signals(
        looked=now,
        heard=heard,
        in_turn=running and ours(work.since),
        loop=work.loop if work.loop and ours(work.loop.since) else None,
        broken=_broken(
            work, mailbox, now, ours_turn=ours(work.last_turn.at if work.last_turn else None)
        ),
    )


def _broken(
    work: Work, mailbox: Mailbox | None, now: datetime, *, ours_turn: bool
) -> Broken | None:
    turn = work.last_turn
    code = mailbox.error if mailbox else ""
    if turn and ours_turn and turn.ending is Ending.BROKEN:
        return Broken(turn.at, turn.reason, turn.code or code)
    if mailbox is None or mailbox.broken is None:
        return None
    if mailbox.reported and mailbox.broken < mailbox.reported:
        return None  # Danach kam `/clear`.
    if now - mailbox.broken < LATE:
        return None  # Mit der Zeit aus dem Protokoll wäre derselbe Abriss gleich ein zweiter.
    return Broken(mailbox.broken, code=code)
