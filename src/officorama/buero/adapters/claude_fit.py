"""Die Quelle „Claude Code“: welche Version läuft und ob wir sie noch verstehen."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import suppress
from dataclasses import replace
from datetime import datetime, timedelta

from officorama.buero.adapters.session_people import Seen
from officorama.buero.domain.unknown import in_one_line, unread
from officorama.buero.ports.doubts import DoubtBook
from officorama.buero.ports.sources import Reading
from officorama.shared.language import sentence
from officorama.sitzungen.application.fitting import Check, Fitting
from officorama.sitzungen.domain.fit import Doubt, Finding, Fit, Part
from officorama.sitzungen.domain.session import Session, Status
from officorama.steuerung.domain.post import Mailbox
from officorama.verbrauch.domain.booking import LedgerError

NAME = "Claude Code"
START_TAKES = timedelta(minutes=1)
"""So lange nach einem Start aus dem Büro kann seine Sitzung beginnen."""
LATE = timedelta(minutes=2)
"""So lange nach dem Ende eines Zuges hätte der Hook sich längst gemeldet."""


class ClaudeFit:
    name = NAME
    interval = 10.0

    def __init__(
        self,
        fitting: Fitting,
        seen: Callable[[], Seen],
        now: Callable[[], datetime],
        book: DoubtBook,
    ) -> None:
        self._fitting = fitting
        self._seen = seen
        self._now = now
        self._book = book
        self._doubts: Mapping[str, Doubt] | None = None
        self._unwritten: dict[str, Doubt] = {}

    def read(self) -> Reading[Fit]:
        seen = self._seen()
        check = self._fitting.look(seen.sessions, seen.inside, seen.complete)
        fit = self._fitting.settle(check, tuple(_hooks(check, seen, self._now())))
        return Reading(replace(fit, doubts=self._remembered(fit, seen)), hint=in_one_line(fit))

    def _remembered(self, fit: Fit, seen: Seen) -> Mapping[str, Doubt] | None:
        """Endet die Sitzung, verschwindet der Befund. Ihre Buchungen bleiben zu klein."""
        now = self._now()
        for session in unread(fit) & seen.inside.keys():
            self._unwritten[session] = Doubt(seen.inside[session], now)
        # Geht es gerade nicht, sagt das die Quelle „Verbrauch“. Der nächste Blick holt es nach.
        with suppress(LedgerError):
            if self._unwritten:
                self._book.doubt(self._unwritten)
            self._doubts = self._book.doubts()
            self._unwritten = {}
        if self._doubts is None:
            return None
        return {**self._doubts, **self._unwritten}


def _hooks(check: Check, seen: Seen, now: datetime) -> Iterator[Finding]:
    for session in check.sessions:
        sample = check.samples.get(session.id)
        if sample is None or not sample.answers:
            continue
        mailbox = seen.mailboxes.get(session.pid)
        if mailbox is None:
            silent = any(_is_hers(session, started, now) for started in seen.unheard)
        else:
            ended = sample.ended
            silent = ended is not None and now - ended >= LATE and _missed_end(session, mailbox)
        if silent:
            yield Finding(Part.HOOKS, sentence("fit.hooks_silent"), frozenset({session.id}))


def _is_hers(session: Session, started: datetime, now: datetime) -> bool:
    """Das Büro startete jemanden, gleich darauf begann sie, und der Briefkasten blieb still."""
    began = session.began
    if began is None or now - began < START_TAKES:
        return False
    return started <= began <= started + START_TAKES


def _missed_end(session: Session, mailbox: Mailbox) -> bool:
    waits = mailbox.hold or mailbox.asks or mailbox.broken
    return session.status is Status.IDLE and not mailbox.free and not waits
