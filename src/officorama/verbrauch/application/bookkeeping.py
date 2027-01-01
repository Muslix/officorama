"""Führt das Kassenbuch: liest Protokolle weiter, bucht jede Antwort einmal und zählt zusammen."""

from collections.abc import Collection, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime

from officorama.verbrauch.domain.booking import KEPT, Amount, LedgerError, Sums, bookings, uses
from officorama.verbrauch.ports.ledger import Ledger, Mark, Opened, Page
from officorama.verbrauch.ports.transcripts import Transcript, Transcripts

BUDGET = 32 * 1024 * 1024
"""So viele Bytes liest eine Runde höchstens je Büro. Beim ersten Mal dauert es darum mehrere."""


@dataclass(frozen=True, slots=True)
class Book:
    office: str
    folder: str
    since: datetime
    """So weit muss es zurückreichen."""
    sessions: Mapping[str, str] = field(default_factory=dict[str, str])
    """Sitzungen, die sicher dazugehören, mit ihrem Ordner."""


@dataclass(frozen=True, slots=True)
class Progress:
    behind: bool = False
    """Es liegt noch Ungelesenes da, die Summen steigen noch."""
    unreadable: int = 0
    unread: frozenset[str] = frozenset()
    """Sitzungen, von denen gerade ein Protokoll fehlt: nicht lesbar, oder es zieht um."""


type Stretch = tuple[datetime, datetime | None]
"""Von wann bis wann, ohne Ende bis jetzt."""


@dataclass(slots=True)
class _Open:
    since: datetime
    marks: dict[str, Mark]
    copies: dict[str, bool] = field(default_factory=dict[str, bool])
    """Von Protokollen, aus denen noch nichts gebucht ist."""
    sums: dict[datetime, Sums] = field(default_factory=dict[datetime, Sums])
    stretches: dict[Stretch, dict[str, Amount]] = field(
        default_factory=dict["Stretch", dict[str, Amount]]
    )


class Bookkeeper:
    """Nicht für mehrere Threads zugleich."""

    def __init__(self, transcripts: Transcripts, ledger: Ledger, budget: int = BUDGET) -> None:
        self._transcripts = transcripts
        self._ledger = ledger
        self._budget = budget
        self._books: dict[str, _Open] = {}
        self._forgot: datetime | None = None

    def catch_up(self, books: Sequence[Book], now: datetime) -> list[Progress]:
        """Bucht in alle offenen Bücher, was dazugekommen ist. Wirft `LedgerError`; dann ist nichts
        verloren."""
        try:
            self._forget(now)
            return [self._catch_up(book, files, now) for book, files in self._shared_out(books)]
        except LedgerError:
            # Vielleicht fing das Buch neu an. Dann stimmt nicht, was wir uns gemerkt haben.
            self._books.clear()
            raise

    def reach(self, office: str, now: datetime) -> datetime:
        """Ab wann in diesem offenen Buch alles steht."""
        return max(self._books[office].since, now - KEPT)

    def sums(self, office: str, begins: Sequence[datetime]) -> list[Sums]:
        """Was seit jedem dieser Zeitpunkte zusammenkam. Wirft `LedgerError`."""
        kept = self._books[office].sums
        with self._starting_over(office):
            found = {begin: kept.get(begin) or self._ledger.sums(office, begin) for begin in begins}
        self._books[office].sums = found
        return [found[begin] for begin in begins]

    def between(
        self, office: str, stretches: Collection[Stretch]
    ) -> dict[Stretch, dict[str, Amount]]:
        """Was in jeder dieser Strecken zusammenkam, je Sitzung. Wirft `LedgerError`."""
        kept = self._books[office].stretches
        with self._starting_over(office):
            found = {
                each: kept[each] if each in kept else self._ledger.between(office, *each)
                for each in stretches
            }
        self._books[office].stretches = found
        return found

    def elsewhere(
        self, office: str, stretches: Collection[Stretch]
    ) -> dict[Stretch, frozenset[str]]:
        """Wer in jeder dieser Strecken in einem anderen Büro antwortete. Wirft `LedgerError`."""
        with self._starting_over(office):
            return {each: self._ledger.elsewhere(office, *each) for each in stretches}

    @contextmanager
    def _starting_over(self, office: str) -> Generator[None]:
        """Fing das Buch neu an, gilt nichts mehr, was wir uns gemerkt haben."""
        try:
            yield
        except LedgerError:
            self._books.pop(office)
            raise

    def _forget(self, now: datetime) -> None:
        if self._forgot is None or now.date() != self._forgot.date():
            self._ledger.forget(now - KEPT)
            self._forgot = now

    def _opened(self, book: Book, now: datetime) -> _Open:
        wanted = max(book.since, now - KEPT)
        known = self._books.get(book.office)
        if known is None or wanted < known.since:
            opened: Opened = self._ledger.open(book.office, wanted)
            known = _Open(opened.since, dict(opened.marks))
            self._books[book.office] = known
        return known

    def _shared_out(self, books: Sequence[Book]) -> list[tuple[Book, list[Transcript]]]:
        """Zu jedem Buch die Protokolle, die es liest. Ist ein Worktree ein eigenes Büro, finden
        zwei dasselbe. Es liest nur das innere, sonst nähmen sie es sich jede Runde wieder weg."""
        found = [(book, self._transcripts.files(book.folder, book.sessions)) for book in books]
        readers: dict[str, Book] = {}
        for book, files in found:
            for file in files:
                other = readers.setdefault(file.key, book)
                readers[file.key] = max(other, book, key=lambda each: len(each.folder))
        return [
            (book, [file for file in files if readers[file.key] is book]) for book, files in found
        ]

    def _catch_up(self, book: Book, files: Sequence[Transcript], now: datetime) -> Progress:
        known = self._opened(book, now)
        since = self.reach(book.office, now)
        recent = [file for file in files if file.written >= since]
        pages: list[Page] = []
        unreadable = 0
        unread: set[str] = set()
        left = self._budget
        for file in sorted(recent, key=lambda file: _turn(file, known)):
            if left <= 0:
                break
            try:
                left = self._read(file, known, since, left, pages)
            except FileNotFoundError:
                unread.add(file.session)  # Zieht gerade um. Nächste Runde steht sie woanders.
            except OSError:
                unread.add(file.session)
                unreadable += 1
        if pages:
            self._ledger.book(book.office, pages)
            marks = {page.transcript: page.mark for page in pages}
            # Eine Sitzung kann aus einem anderen Buch gekommen sein. Dort gilt nichts mehr davon.
            for each in self._books.values():
                for key in marks:
                    each.marks.pop(key, None)
                if any(page.bookings for page in pages):
                    each.sums, each.stretches = {}, {}
            known.marks |= marks
        return Progress(left <= 0, unreadable, frozenset(unread))

    def _read(
        self, file: Transcript, known: _Open, since: datetime, left: int, pages: list[Page]
    ) -> int:
        """Hängt an, was dazukam, und liefert, wie viele Bytes in dieser Runde noch übrig sind."""
        mark = known.marks.get(file.key)
        while left > 0:
            bite = file.read(mark.bookmark if mark else None, since)
            if bite is None or (mark and bite.bookmark == mark.bookmark):
                break  # Nichts Neues, oder erst eine halbe Zeile.
            found, rereads = bookings(bite.rows, file.helper, bool(mark and mark.rereads))
            copy = _is_copy(file, known)
            opens = mark.opens if mark else bite.beginning and not (file.helper or copy)
            first = found[0].answer if opens and found else None
            mark = Mark(bite.bookmark, rereads, copy, opens and first is None)
            fresh = [booking for booking in found if booking.at >= since]
            used = [use for use in uses(bite.rows) if use.at >= since]
            pages.append(Page(file.key, file.session, file.written, mark, fresh, used, first))
            left -= bite.length
            if not bite.more:
                break
        return left


def _turn(file: Transcript, known: _Open) -> tuple[bool, bool, bool, datetime, str]:
    """Zuerst, was wir schon kennen. Dann Sitzungen vor Kopien vor Helfern und das Ältere zuerst:
    Steht eine Antwort zweimal da, gehört sie so der Sitzung, die sie bekommen hat."""
    return (
        file.key not in known.marks,
        file.helper is not None,
        _is_copy(file, known),
        file.written,
        file.key,
    )


def _is_copy(file: Transcript, known: _Open) -> bool:
    if mark := known.marks.get(file.key):
        return mark.copy
    if file.key not in known.copies:
        known.copies[file.key] = file.helper is None and file.is_copy()
    return known.copies[file.key]
