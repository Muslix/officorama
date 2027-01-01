"""Hält einmal fest, was eine fertige Karte brauchte, denn Verlauf und Kassenbuch vergessen es nach
30 Tagen (docs/adr/0053-zahlen-und-aenderungen.md). Was sie nicht sicher wissen, bleibt offen."""

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from officorama.board.application.measuring import Measuring, Unmeasured
from officorama.board.domain.actors import USER
from officorama.board.domain.measuring import Figures
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.stints import Stint
from officorama.buero.domain.readings import Boards, Condition, Office
from officorama.buero.domain.spending import Consumption
from officorama.sitzungen.domain.beginning import Beginning
from officorama.sitzungen.domain.fit import Doubt
from officorama.verlauf.application.looking_back import LookingBack
from officorama.verlauf.domain.days import ProjectDay
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import HistoryError, Stretch

HOLE = timedelta(minutes=1)
"""Fehlt mehr im Verlauf, lief das Büro nicht."""
SETTLES = timedelta(minutes=1)
"""So lange nach dem Ende wartet das Messen: Bis dahin steht die letzte Antwort sicher im Protokoll,
und ob darin Tokens fehlen, hat auch jemand nachgesehen."""


@dataclass(frozen=True, slots=True)
class Ledger:
    """Was das Kassenbuch zu einem Büro weiß."""

    reach: datetime
    """Ab hier steht alles darin. Was davor anfing, hat keinen Verbrauch."""
    spent: Callable[[Collection[Stint]], Consumption]
    missing: Callable[[Collection[Stint]], bool]
    """Ob in dieser Zeit etwas gebucht ist, das dazugehören kann und in `spent` fehlt: von einer
    Sitzung, die niemandem gehört, oder von derselben Person in einem anderen Büro."""
    firsts: Callable[[], Sequence[tuple[str, str, datetime]]]
    """Je Sitzung ihre Person, ihre Kennung und wann sie zum ersten Mal antwortete."""
    beginning: Callable[[str], Beginning | None]
    owners: Mapping[str, str] = field(default_factory=dict[str, str])
    """Je Sitzung ihre Person. Leer, solange noch niemand nachsah, wer da ist."""
    unread: Collection[str] = ()
    """Sitzungen, von denen gerade ein Protokoll fehlt: Ihre Summen sind vielleicht zu klein."""

    def has_read(self, people: Collection[str]) -> bool:
        """Ob feststeht, welche Sitzungen wem gehören, und von diesen Personen kein Protokoll fehlt.
        Gehört eines niemandem, ist es vielleicht von ihnen."""
        lacking = {self.owners.get(session) for session in self.unread}
        return bool(self.owners) and lacking.isdisjoint({*people, None})

    def is_whole(
        self, office: Office, stints: Collection[Stint], doubts: Mapping[str, Doubt]
    ) -> bool:
        """Ob `spent` sicher alles enthält, was diese Personen in dieser Zeit verbrauchten."""
        if not {stint.person for stint in stints} <= set(self.owners.values()):
            return False  # Jemanden davon hat das Büro vergessen.
        if self.missing(stints):
            return False
        return not any(
            doubt.spoils(stint.since) and self._may_be_of(stint.person, session, doubt, office)
            for stint in stints
            for session, doubt in doubts.items()
        )

    def _may_be_of(self, person: str, session: str, doubt: Doubt, office: Office) -> bool:
        owner = self.owners.get(session)
        return owner == person or (owner is None and doubt.office == office.id)


class CardMeter:
    def __init__(
        self,
        numbers: Measuring,
        history: LookingBack,
        doubts: Callable[[], Mapping[str, Doubt]],
        now: Callable[[], datetime],
    ) -> None:
        self._numbers = numbers
        self._history = history
        self._doubts = doubts
        self._now = now
        self._waiting: dict[str, tuple[int, Sequence[Unmeasured]]] = {}
        """Je Büro, was nach welcher Änderung am Board noch zu messen ist. So liest es das Board
        nicht jedes Mal neu, während es auf ein Protokoll wartet."""

    def measure(self, office: Office, boards: Boards, ledger: Ledger) -> None:
        board = boards.get(office.id)
        if board is None:
            return
        change, waiting = self._waiting.pop(office.id, (None, ()))
        try:
            if change != board.change:
                waiting = self._numbers.unmeasured(office.id)
            left: list[Unmeasured] = []
            for card in waiting:
                if self._is_ready(card, ledger):
                    figures = self._figures(office, card, ledger)
                    self._numbers.record(office.id, card.number, figures)
                else:
                    left.append(card)
        except HistoryError, BoardError:
            return  # Das sagen schon die Quellen „Verlauf“ und „Board“. Beim nächsten Mal wieder.
        self._waiting[office.id] = board.change, left

    def _is_ready(self, card: Unmeasured, ledger: Ledger) -> bool:
        """Was jetzt dasteht, gilt für immer. Darum wartet es, solange niemand weiß, welche
        Sitzungen wem gehören, oder ein Protokoll von jemandem fehlt, der daran saß. Reicht das
        Kassenbuch nicht mehr so weit zurück, hilft auch Warten nicht."""
        if self._now() - card.done < SETTLES:
            return False
        if not card.held or card.held[0].since < ledger.reach:
            return True
        return ledger.has_read({stint.person for stint in card.held})

    def _figures(self, office: Office, card: Unmeasured, ledger: Ledger) -> Figures:
        if not card.held or not card.worked:
            return Figures(card.done)
        begun = card.held[0].since
        knows = begun >= ledger.reach
        answered = ledger.spent(card.worked) if knows else Consumption()
        # Der Nutzer nimmt auch Karten. Er hat keine Sitzung und verbraucht nichts.
        worked = [stint for stint in card.worked if stint.person != USER.id]
        whole = knows and ledger.is_whole(office, worked, self._doubts())
        spent = answered.weighted or None if whole else None
        read = _read(card, ledger)
        found = self._history.day([office.folder], Period(begun, card.done))
        if found.first is None or found.first > begun:
            return Figures(card.done, spent=spent, read=read)
        [day] = found.projects
        return Figures(
            card.done,
            held=_held(card.held, day.stretches, found.recorded),
            messages=_messages(card.worked, day, ledger) if answered.answers else None,
            spent=spent,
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
    holes = [
        hole for stint in stints if stint.person != USER.id for hole in _holes(stint, day.stretches)
    ]
    if holes and (ledger.spent(holes).answers or ledger.missing(holes)):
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
    if ledger.missing([Stint(first.person, at, first.since)]):
        return None  # Vielleicht fing sie danach noch eine an, von der niemand weiß.
    found = ledger.beginning(session)
    return found.read if found and found.done else None
