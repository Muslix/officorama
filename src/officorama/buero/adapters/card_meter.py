"""Hält einmal fest, was eine fertige Karte brauchte, denn Verlauf und Kassenbuch vergessen es nach
30 Tagen (docs/adr/0053-zahlen-und-aenderungen.md). Was sie nicht sicher wissen, bleibt offen."""

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from officorama.board.application.measuring import Measuring, Unmeasured
from officorama.board.domain.measuring import Figures
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.stints import Stint
from officorama.buero.domain.readings import Boards, Condition, Office
from officorama.buero.domain.spending import Consumption
from officorama.sitzungen.domain.beginning import Beginning
from officorama.verlauf.application.looking_back import LookingBack
from officorama.verlauf.domain.days import ProjectDay
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import HistoryError, Stretch

HOLE = timedelta(minutes=1)
"""Fehlt mehr im Verlauf, lief das Büro nicht."""


@dataclass(frozen=True, slots=True)
class Ledger:
    """Was das Kassenbuch zu einem Büro weiß."""

    since: datetime
    """Von Karten, die davor anfingen, nennt es keinen Verbrauch."""
    reach: datetime
    """Ab hier steht alles darin."""
    spent: Callable[[Collection[Stint]], Consumption]
    firsts: Callable[[], Sequence[tuple[str, str, datetime]]]
    """Je Sitzung ihre Person, ihre Kennung und wann sie zum ersten Mal antwortete."""
    beginning: Callable[[str], Beginning | None]
    owners: Mapping[str, str] = field(default_factory=dict[str, str])
    """Je Sitzung ihre Person. Leer, solange die Personen noch nicht geladen sind."""
    unread: Collection[str] = ()
    """Sitzungen, von denen gerade ein Protokoll fehlt: Ihre Summen sind vielleicht zu klein."""


class CardMeter:
    def __init__(self, numbers: Measuring, history: LookingBack) -> None:
        self._numbers = numbers
        self._history = history
        self._seen: dict[str, int] = {}
        """Je Büro, bis zu welcher Änderung am Board alles gemessen ist."""

    def measure(self, office: Office, boards: Boards, ledger: Ledger) -> None:
        board = boards.get(office.id)
        if board is None or self._seen.get(office.id) == board.change:
            return
        try:
            for card in self._numbers.unmeasured(office.id):
                self._numbers.record(office.id, card.number, self._figures(office, card, ledger))
        except HistoryError, BoardError:
            return  # Das sagen schon die Quellen „Verlauf“ und „Board“. Beim nächsten Mal wieder.
        self._seen[office.id] = board.change

    def _figures(self, office: Office, card: Unmeasured, ledger: Ledger) -> Figures:
        if not card.held or not card.worked:
            return Figures(card.done)
        begun = card.held[0].since
        spent = ledger.spent(card.worked) if begun >= ledger.since else Consumption()
        read = _read(card, ledger)
        found = self._history.day([office.folder], Period(begun, card.done))
        if found.first is None or found.first > begun:
            return Figures(card.done, spent=spent.weighted or None, read=read)
        [day] = found.projects
        return Figures(
            card.done,
            held=_held(card.held, day.stretches, found.recorded),
            messages=_messages(card.worked, day, ledger) if spent.answers else None,
            spent=spent.weighted or None,
            read=read,
        )


def _held(
    stints: Iterable[Stint], stretches: Sequence[Stretch], recorded: Sequence[Period]
) -> float | None:
    """`None`, wenn das Büro dazwischen zu war und niemand weiß, ob sie da angehalten war."""
    seconds = 0.0
    for stint in stints:
        if stint.until is None or stint.until <= stint.since:
            continue
        holds = list(_holds(stint.person, stretches))
        for hole in _between(recorded, Period(stint.since, stint.until)):
            if not any(begin <= hole.begin and hole.end <= end for begin, end in holds):
                return None
        within = Period(stint.since, stint.until)
        seconds += sum(within.seconds_within(begin, end) for begin, end in holds)
    return seconds


def _between(recorded: Sequence[Period], period: Period) -> Iterator[Period]:
    """Wann das Büro in dieser Zeit zu war."""
    at = period.begin
    for open_ in recorded:
        if min(open_.begin, period.end) - at > HOLE:
            yield Period(at, min(open_.begin, period.end))
        at = max(at, open_.end)
    if period.end - at > HOLE:
        yield Period(at, period.end)


def _holds(person: str, stretches: Sequence[Stretch]) -> Iterator[tuple[datetime, datetime]]:
    """War jemand vor und nach einer Lücke angehalten, war er es auch dazwischen: Ein „Hold“ löst
    sich nicht, wenn das Büro schließt."""
    before: Stretch | None = None
    for stretch in _of(person, stretches):
        if stretch.condition == Condition.ON_HOLD:
            on = before is not None and before.condition == Condition.ON_HOLD
            yield (before.end if on and before else stretch.begin), stretch.end
        before = stretch


def _messages(stints: Sequence[Stint], day: ProjectDay, ledger: Ledger) -> int | None:
    """`None`, wenn sie arbeitete, während das Büro zu war: Dann fehlen vielleicht welche."""
    holes = [hole for stint in stints for hole in _holes(stint, day.stretches)]
    if holes and ledger.spent(holes).answers:
        return None
    return sum(
        said.sender == stint.person and stint.since <= said.at and _until(said.at, stint)
        for stint in stints
        for said in day.said
    )


def _until(at: datetime, stint: Stint) -> bool:
    return stint.until is None or at < stint.until


def _holes(stint: Stint, stretches: Sequence[Stretch]) -> Iterator[Stint]:
    """Wann der Verlauf nichts von ihr weiß."""
    at = stint.since
    end = stint.until or stint.since
    for stretch in _of(stint.person, stretches):
        if stretch.end <= at:
            continue
        if min(stretch.begin, end) - at > HOLE:
            yield Stint(stint.person, at, min(stretch.begin, end))
        at = stretch.end
    if end - at > HOLE:
        yield Stint(stint.person, at, end)


def _of(person: str, stretches: Iterable[Stretch]) -> list[Stretch]:
    mine = (stretch for stretch in stretches if stretch.person == person)
    return sorted(mine, key=lambda stretch: stretch.begin)


def _read(card: Unmeasured, ledger: Ledger) -> int | None:
    """Nur, wenn die Sitzung mit dieser Karte begann: Sonst gehört es zu einer anderen."""
    first = card.held[0]
    begun = [
        (at, session)
        for person, session, at in ledger.firsts()
        if person == first.person and at <= first.since
    ]
    if not begun:
        return None
    at, session = max(begun)
    if card.before and card.before >= at:
        return None
    found = ledger.beginning(session)
    return found.read if found and found.done else None
