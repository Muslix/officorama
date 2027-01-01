"""Verfolgt die Protokolle der laufenden Sitzungen und sagt, was neu ist und was jede gerade tut."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from itertools import chain

from officorama.shared.language import Sentence, sentence, together
from officorama.sitzungen.domain.contacts import Contacts
from officorama.sitzungen.domain.events import (
    Answered,
    EffortSet,
    Entry,
    Event,
    MessageReceived,
    MessageSent,
    Said,
    Spent,
    Titled,
    Told,
    UserWrote,
    Woken,
)
from officorama.sitzungen.domain.journal import Heard, Journal, Work
from officorama.sitzungen.domain.session import Session
from officorama.sitzungen.ports.transcripts import Beginning, Page, Transcripts, UnreadableError

DELAY = timedelta(seconds=10)
"""So spät nach ihrem Zeitstempel sehen wir die erste Zeile einer neuen Datei höchstens: Claude Code
schreibt sie verzögert, und manchmal müssen wir die Datei erst suchen."""
FOREIGN_ROWS = 200
"""Nach so vielen unverständlichen Zeilen am Stück hat sich wohl das Format geändert.

Bis etwa 75 sind normal, zum Beispiel Anhänge und Buchführung am Anfang einer Sitzung.
"""
FIRST_MESSAGES = 3
"""So viele Nachrichten des Nutzers gelten als der Anfang des Gesprächs."""
FIRST_WORDS = 2000
"""So viele Zeichen merken wir uns von jeder."""


@dataclass(frozen=True, slots=True)
class News:
    session: str
    event: Event


@dataclass(frozen=True, slots=True)
class Tally:
    """Wie viel wir von den Protokollen einer Sitzung verstehen."""

    rows: int = 0
    skipped: int = 0
    """Kaputte Zeilen und solche, die uns nichts angehen oder die wir nicht kennen."""
    skipped_in_a_row: int = 0

    def after(self, understood: bool) -> Tally:
        if understood:
            return Tally(self.rows + 1, self.skipped, 0)
        return Tally(self.rows + 1, self.skipped + 1, self.skipped_in_a_row + 1)


@dataclass(frozen=True, slots=True)
class Round:
    """Was eine Runde durch alle Protokolle ergeben hat."""

    work: Mapping[str, Work]
    """Je Sitzung, die ein Protokoll hat."""
    news: tuple[News, ...]
    """Seit der vorigen Runde geschehen, nach der Zeit geordnet, jedes genau einmal."""
    opening: Mapping[str, tuple[str, ...]]
    """Je Sitzung, was der Nutzer ihr als Erstes schrieb: Darin steht oft, wer sie ist."""
    hint: str | Sentence | None
    """Was an den Protokollen nicht lesbar war, als Satzteil für `quellen` im Stand."""
    heard: Mapping[str, Heard] = field(default_factory=dict[str, Heard])
    """Je Sitzung, die ein Protokoll hat."""


class _Followed:
    def __init__(self) -> None:
        self.journal = Journal()
        self.tally = Tally()
        self.latest: dict[str | None, datetime] = {}
        """Je Datei, benannt nach dem Helfer, der späteste Zeitstempel, den wir schon kennen."""
        self.heard: datetime | None = None
        self.opening: tuple[str, ...] = ()
        self.opening_known = False
        """Der Anfang stammt aus der Datei selbst. Was später kommt, gehört nicht mehr dazu."""

    def date(self, helper: str | None, entry: Entry) -> None:
        if not isinstance(entry, Titled | EffortSet):
            self.latest[helper] = max(entry.at, self.latest.get(helper, entry.at))

    def hear(self, page: Page) -> None:
        """Merkt sich, wie das Gespräch begann."""
        if page.helper is not None:
            return
        if page.beginning in (Beginning.AGAIN, Beginning.OPENING):
            self.opening, self.opening_known = (), False
        if not self.opening_known:
            entries = (entry for row in page.rows for entry in row or ())
            wrote = (e.text[:FIRST_WORDS] for e in entries if isinstance(e, UserWrote))
            self.opening = (*self.opening, *wrote)[:FIRST_MESSAGES]
            self.opening_known = page.beginning is Beginning.OPENING


class Follower:
    """Ruft man regelmäßig auf, immer aus demselben Thread, etwa jede Sekunde.

    Was schon im Protokoll stand, bevor das Büro zusah, zählt für `work`, aber nie als Neues: Sonst
    spielte das Büro beim Start und bei jeder fortgesetzten Sitzung die Vergangenheit noch einmal.
    """

    def __init__(self, transcripts: Transcripts, now: Callable[[], datetime]) -> None:
        self._transcripts = transcripts
        self._now = now
        self._followed: dict[str, _Followed] = {}
        self._contacts = Contacts()
        self._last_round: datetime | None = None

    def read(self, running: Sequence[Session]) -> Round:
        """`running` sind nur Sitzungen, die wirklich leben: An die anderen kommt keine Post."""
        now = self._now()
        news: list[News] = []
        unreadable: list[str] = []
        for session in running:
            try:
                for page in self._transcripts.news(session, now):
                    followed = self._followed.setdefault(session.id, _Followed())
                    followed.hear(page)
                    followed.heard = now
                    news += [News(session.id, event) for event in self._turn(followed, page, now)]
            except UnreadableError:
                unreadable.append(session.name)
                if session.id in self._followed:
                    self._followed[session.id].heard = now
        for session in running:
            # Endet sie, bevor jemand antwortet, steht ihre Adresse nirgends mehr.
            self._contacts.learn(session.address, session.name)
        self._last_round = now
        return Round(
            work={
                session.id: self._followed[session.id].journal.work()
                for session in running
                if session.id in self._followed
            },
            # Erst jetzt ist bekannt, wer in dieser Runde unter welcher Adresse geschrieben hat.
            news=tuple(
                sorted(
                    (self._addressed(item, running) for item in news),
                    key=lambda item: item.event.at,
                )
            ),
            opening={
                session.id: self._followed[session.id].opening
                for session in running
                if session.id in self._followed
            },
            hint=self._hint(running, unreadable),
            heard={
                session.id: Heard(
                    followed.heard or now, max(followed.latest.values(), default=None)
                )
                for session in running
                if (followed := self._followed.get(session.id))
            },
        )

    def tally(self, session: str) -> Tally:
        followed = self._followed.get(session)
        return followed.tally if followed else Tally()

    def _turn(self, followed: _Followed, page: Page, now: datetime) -> Iterator[Event]:
        """Trägt eine Seite ins Journal ein und liefert, was davon wirklich neu ist."""
        if page.beginning is Beginning.OPENING:
            return
        if page.beginning is Beginning.LAST:
            for entry in chain.from_iterable(row or () for row in page.rows):
                followed.date(page.helper, entry)
            return
        since = self._new_since(followed, page, now)
        if page.beginning is Beginning.AGAIN and page.helper is None:
            followed.journal = Journal()  # sonst zählte dieselbe Zusammenfassung zweimal
        for row in page.rows:
            followed.tally = followed.tally.after(understood=row is not None)
            for entry in row or ():
                new = followed.journal.add(entry)
                followed.date(page.helper, entry)
                if isinstance(entry, Titled | EffortSet):
                    continue
                if isinstance(entry, MessageReceived):
                    self._contacts.learn(entry.address, entry.name)
                happened = not isinstance(entry, Woken | Told | Answered | Said | Spent)
                if new and happened and (since is None or entry.at > since):
                    yield entry

    def _new_since(self, followed: _Followed, page: Page, now: datetime) -> datetime | None:
        """Was nicht später geschah, ist Vergangenheit; `None`, wenn alles auf der Seite neu ist."""
        if page.beginning is Beginning.CONTINUED:
            return None
        if page.beginning is Beginning.AGAIN:
            return followed.latest.get(page.helper, now)
        return self._last_round - DELAY if self._last_round else now

    def _addressed(self, item: News, running: Sequence[Session]) -> News:
        event = item.event
        if not isinstance(event, MessageSent) or not event.text:
            return item
        recipient = self._contacts.recipient(event.to, item.session, running)
        to = self._contacts.name_of(event.to)
        return replace(item, event=replace(event, to=to, recipient=recipient))

    def _hint(self, running: Sequence[Session], unreadable: list[str]) -> str | Sentence | None:
        foreign = [
            session.name
            for session in running
            if self.tally(session.id).skipped_in_a_row >= FOREIGN_ROWS
        ]
        return together(
            sentence(key, names=", ".join(names))
            for names, key in (
                (unreadable, "source.transcript_unreadable"),
                (foreign, "source.transcript_not_understood"),
            )
            if names
        )
