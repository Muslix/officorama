"""Die Quelle „Verbrauch“ am echten PC: was die Antworten je Büro und Sitzung gekostet haben."""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

from officorama.board.domain.stints import Stint
from officorama.buero.adapters.card_meter import CardMeter, Ledger
from officorama.buero.adapters.round_meter import RoundMeter
from officorama.buero.domain.beginnings import Grown, Start, grown, start_of
from officorama.buero.domain.bringing import WHOLE
from officorama.buero.domain.offices import office_of
from officorama.buero.domain.readings import Boards, Office, Offices, People, Teams
from officorama.buero.domain.spending import (
    Baseline,
    CardSpending,
    Consumption,
    Former,
    OfficeSpending,
    Span,
    Spending,
    newest,
    total,
)
from officorama.buero.ports.sources import Reading, SourceError
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.beginning import Beginning
from officorama.verbrauch.application.bookkeeping import Book, Bookkeeper, Progress
from officorama.verbrauch.domain.booking import KEPT, Amount, LedgerError, Sums

_DAYS_BEFORE = timedelta(days=6)
_CALM = 10.0
_CATCHING_UP = 3.0


@dataclass(frozen=True, slots=True)
class _Begins:
    today: datetime
    week: datetime
    review: datetime | None


class ProjectSpending:
    name = "Verbrauch"  # kein Text: So heißt die Quelle.

    def __init__(
        self,
        bookkeeper: Bookkeeper,
        offices: Callable[[], Offices],
        people: Callable[[], People],
        known: Callable[[], Mapping[str, Former]],
        teams: Callable[[], Teams],
        now: Callable[[], datetime],
        midnight: Callable[[date], datetime],
        beginning: Callable[[str], Beginning | None] = lambda _: None,
        boards: Callable[[], Boards] = dict,
        meter: CardMeter | None = None,
        rounds: RoundMeter | None = None,
        watched: Callable[[], Collection[str]] = frozenset,
    ) -> None:
        """`midnight` sagt, wann ein Tag begann: Am Tag nach der Zeitumstellung sind das keine 24
        Stunden. `beginning` liest, womit eine Sitzung anfing, `boards` nennt, wer wann an
        welcher Karte saß. `meter` hält fest, was fertige Karten brauchten, `rounds`, was
        Meetings kosteten, beide nur in Büros aus `watched`: Dort steht fest, wer da ist."""
        self._bookkeeper = bookkeeper
        self._offices = offices
        self._people = people
        self._known = known
        self._teams = teams
        self._now = now
        self._midnight = midnight
        self._beginning = beginning
        self._boards = boards
        self._meters = [each for each in (meter, rounds) if each]
        self._watched = watched
        self._behind = False
        self._grown: Mapping[str, tuple[Grown, ...]] = {}

    @property
    def interval(self) -> float:
        """Beim ersten Mal liegen Tage an Protokollen da, das soll keine Stunde dauern."""
        return _CATCHING_UP if self._behind else _CALM

    def read(self) -> Reading[Spending]:
        now = self._now()
        offices = self._offices()
        books = [self._book(office, offices, now) for office in offices]
        try:
            # Erst alles lesen, dann zählen: Dabei kann eine Sitzung das Büro wechseln.
            progress = self._bookkeeper.catch_up([book for book, _ in books], now)
            spent = {
                book.office: replace(
                    self._sums(book.office, begins), cards=self._cards(book.office, begins.week)
                )
                for book, begins in books
            }
            # Solange noch Protokolle fehlen, wäre jede Zahl zu klein, und sie gälte für immer.
            if self._meters and not any(each.behind for each in progress):
                unread = frozenset[str]().union(*(each.unread for each in progress))
                for office, each in zip(offices, progress, strict=True):
                    ledger = self._ledger(office, now, each.unread, unread)
                    for meter in self._meters:
                        meter.measure(office, self._boards(), ledger)
        except LedgerError as error:
            raise SourceError(error.why) from error
        self._behind = any(each.behind for each in progress)
        spent = {
            office.id: self._with_starts(office, offices, spent[office.id]) for office in offices
        }
        self._grown = {office: each.grown for office, each in spent.items() if each.grown}
        return Reading(Spending(spent, self._known()), hint=_hint(progress))

    def grown(self) -> Mapping[str, tuple[Grown, ...]]:
        """Je Büro, was bei der letzten Lesung zu groß war. Aus jedem Thread."""
        return self._grown

    def _book(self, office: Office, offices: Offices, now: datetime) -> tuple[Book, _Begins]:
        week = self._midnight(now.date() - _DAYS_BEFORE)
        team = self._teams().get(office.id)
        held = team.review.held if team and team.review else None
        # Weiter reicht das Kassenbuch nicht. Die Seite nennt den Beginn, den sie bekommt.
        review = max(held, self._midnight(now.date() - KEPT + timedelta(days=1))) if held else None
        # Nach dem Ordner, nicht nach `person.office`: Hat eben ein Büro geschlossen, steht dort
        # noch das alte.
        sessions = {
            session: person.folder
            for person in self._people()
            if person.folder and office_of(person.folder, offices) == office
            for session in person.all_sessions
        }
        book = Book(office.id, office.folder, min(week, review or week), sessions)
        return book, _Begins(self._midnight(now.date()), week, review)

    def _with_starts(
        self, office: Office, offices: Offices, spent: OfficeSpending
    ) -> OfficeSpending:
        starts: list[Start] = []
        for person in self._people():
            if person.folder and office_of(person.folder, offices) == office:
                session = person.all_sessions[-1]
                if begun := self._beginning(session):
                    starts.append(start_of(session, begun, person.folder))
        team = self._teams().get(office.id)
        outlived = WHOLE if team and team.rules.taken else ()
        large = grown(starts, lambda name: _size(Path(office.folder, name)), outlived)
        return replace(spent, starts=tuple(starts), grown=large)

    def _cards(self, office: str, week: datetime) -> tuple[CardSpending, ...]:
        board = self._boards().get(office)
        # Was vor dieser Woche war, zählt nicht mit, wie bei den Personen.
        cards = {
            card: [
                replace(stint, since=max(stint.since, week))
                for stint in card.stints
                if stint.until is None or stint.until > week
            ]
            for card in (board.worked if board else ())
        }
        wanted = {(stint.since, stint.until) for stints in cards.values() for stint in stints}
        spent = self._bookkeeper.between(office, wanted)
        owners = {session: owner.person for session, owner in self._known().items()}
        found = [
            CardSpending(
                card.number,
                card.title,
                stints[-1].person,
                stints[-1].until,
                total(
                    consumption(amount)
                    for stint in stints
                    for session, amount in spent[stint.since, stint.until].items()
                    if owners.get(session) == stint.person
                ),
                tuple((stint.person, stint.since) for stint in stints),
            )
            for card, stints in cards.items()
            if stints
        ]
        return newest(found)

    def _ledger(
        self, office: Office, now: datetime, unread: Collection[str], anywhere: Collection[str]
    ) -> Ledger:
        """`unread` fehlt von den Protokollen dieses Büros, `anywhere` von allen."""
        reach = self._bookkeeper.reach(office.id, now)
        # Erst fragen, ob jemand nachsah, dann, wen es kennt: So ist die Antwort nie älter.
        looked = office.id in self._watched()
        owners = {session: owner.person for session, owner in self._known().items() if looked}

        def firsts() -> list[tuple[str, str, datetime]]:
            [sums] = self._bookkeeper.sums(office.id, [reach])
            return [
                (owners[first.session], first.session, first.at)
                for first in sums.firsts
                if first.session in owners
            ]

        def spent(stints: Collection[Stint]) -> Consumption:
            wanted = {(stint.since, stint.until) for stint in stints}
            found = self._bookkeeper.between(office.id, wanted)
            return total(
                consumption(amount)
                for stint in stints
                for session, amount in found[stint.since, stint.until].items()
                if owners.get(session) == stint.person
            )

        def missing(stints: Collection[Stint]) -> bool:
            wanted = {(stint.since, stint.until) for stint in stints}
            here = self._bookkeeper.between(office.id, wanted)
            elsewhere = self._bookkeeper.elsewhere(office.id, wanted)
            return any(
                not here[each].keys() <= owners.keys()
                or stint.person in {owners.get(session) for session in elsewhere[each]}
                for stint in stints
                for each in [(stint.since, stint.until)]
            )

        # Gehört eine niemandem, geht sie nur das Büro etwas an, in dem sie liegt.
        lacking = {session for session in anywhere if session in owners or session in unread}
        return Ledger(reach, spent, missing, firsts, self._beginning, owners, lacking)

    def _sums(self, office: str, begins: _Begins) -> OfficeSpending:
        wanted = [begins.today, begins.week, *([begins.review] if begins.review else [])]
        sums = self._bookkeeper.sums(office, wanted)
        spans = [_span(begin, each) for begin, each in zip(wanted, sums, strict=True)]
        unknown = {model for each in sums for model in each.unknown_models}
        longest = max(sums, key=lambda each: len(each.models))
        return OfficeSpending(
            today=spans[0],
            week=spans[1],
            review=spans[2] if begins.review else None,
            unknown_models=tuple(sorted(unknown)),
            models=tuple(model for model in longest.models if model),
            baselines=tuple(
                Baseline(each.session, each.at, each.context) for each in sums[1].firsts
            ),
        )


def _size(file: Path) -> int | None:
    try:
        return file.stat().st_size
    except OSError:
        return None


def _span(since: datetime, sums: Sums) -> Span:
    return Span(since, {session: consumption(each) for session, each in sums.sessions.items()})


def consumption(amount: Amount) -> Consumption:
    return Consumption(
        weighted=round(amount.weighted),
        answers=amount.answers,
        input=amount.tokens.input,
        cache_write=amount.tokens.cache_write,
        cache_read=amount.tokens.cache_read,
        output=amount.tokens.output,
        reread=round(amount.reread),
    )


def _hint(progress: list[Progress]) -> Sentence | None:
    if unreadable := sum(each.unreadable for each in progress):
        return sentence("source.transcripts", count=unreadable)
    if any(each.behind for each in progress):
        return sentence("source.still_reading")
    return None
