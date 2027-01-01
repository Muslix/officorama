"""Was das Team verbraucht hat: gelesen je Sitzung, gezeigt je Person."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from officorama.buero.domain.beginnings import Grown, Start
from officorama.sitzungen.domain.fit import Doubt, too_small


@dataclass(frozen=True, slots=True)
class Consumption:
    """Verbrauch in einer Zeit, in Tokens."""

    weighted: int = 0
    """Alles zusammen, gewichtet nach der Preisliste (docs/spec.md, 3.7)."""
    answers: int = 0
    input: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0
    reread: int = 0
    """Der Teil von `weighted`, den das neue Einlesen nach Zusammenfassungen kostete."""

    def __add__(self, other: Consumption) -> Consumption:
        return Consumption(
            weighted=self.weighted + other.weighted,
            answers=self.answers + other.answers,
            input=self.input + other.input,
            cache_write=self.cache_write + other.cache_write,
            cache_read=self.cache_read + other.cache_read,
            output=self.output + other.output,
            reread=self.reread + other.reread,
        )


def total(parts: Iterable[Consumption]) -> Consumption:
    return sum(parts, Consumption())


@dataclass(frozen=True, slots=True)
class Span:
    """Von einem Zeitpunkt bis jetzt."""

    since: datetime
    sessions: Mapping[str, Consumption] = field(default_factory=dict[str, Consumption])
    """Je Kennung einer Sitzung, auch solcher, die es nicht mehr gibt."""


@dataclass(frozen=True, slots=True)
class Baseline:
    """Womit eine Sitzung begann: ihr Kontext bei der ersten Antwort."""

    session: str
    at: datetime
    tokens: int


BASELINES_SHOWN = 12


@dataclass(frozen=True, slots=True)
class CardSpending:
    """Was die Arbeit an einer Karte kostete."""

    number: int
    title: str
    person: str
    """Kennung dessen, der zuletzt daran saß."""
    ended: datetime | None
    """Wann er sie abgab oder zurückgab; `None`, solange er noch daran sitzt."""
    consumption: Consumption
    stints: tuple[tuple[str, datetime], ...] = ()
    """Wer daran saß, je mit dem Beginn."""


CARDS_SHOWN = 12


@dataclass(frozen=True, slots=True)
class OfficeSpending:
    today: Span
    week: Span
    """Heute und die sechs Tage davor."""
    review: Span | None = None
    """Seit dem letzten Rückblick; `None`, wenn es noch keinen gab."""
    unknown_models: tuple[str, ...] = ()
    models: tuple[str, ...] = ()
    """Kennungen aller Modelle, die in dieser Zeit antworteten, das zuletzt benutzte zuerst."""
    starts: tuple[Start, ...] = ()
    """Was die Sitzungen, die gerade da sind, bis zur ersten Arbeit lasen."""
    grown: tuple[Grown, ...] = ()
    """Was Sitzungen beim Anfangen lesen und zu groß geworden ist, das Größte zuerst."""
    baselines: tuple[Baseline, ...] = ()
    """Der letzten 7 Tage, die neueste zuerst."""
    cards: tuple[CardSpending, ...] = ()
    """An denen in den letzten 7 Tagen jemand saß, und nur, was sie in dieser Zeit kosteten. Zuerst,
    woran noch gearbeitet wird, dann das zuletzt Abgegebene."""


@dataclass(frozen=True, slots=True)
class Former:
    """Wem eine Sitzung gehört oder gehörte, auch wenn die Person nicht mehr im Büro ist."""

    person: str
    name: str
    role: str | None


@dataclass(frozen=True, slots=True)
class Spending:
    offices: Mapping[str, OfficeSpending] = field(default_factory=dict[str, OfficeSpending])
    """Fehlt ein Büro, ist sein Verbrauch noch nicht gelesen."""
    known: Mapping[str, Former] = field(default_factory=dict[str, Former])
    """Je Kennung einer Sitzung."""


@dataclass(frozen=True, slots=True)
class Share:
    """Was eine Person davon verbraucht hat. Ohne Person sind es Sitzungen, die niemand kennt."""

    owner: Former | None
    consumption: Consumption


@dataclass(frozen=True, slots=True)
class SpanState:
    since: datetime
    shares: tuple[Share, ...] | None
    """Wer am meisten verbraucht hat, steht vorn. Was niemandem gehört, steht am Ende. `None`, wenn
    Tokens fehlen: Dann wäre die Summe zu klein."""

    @property
    def total(self) -> Consumption | None:
        if self.shares is None:
            return None
        return total(share.consumption for share in self.shares)


@dataclass(frozen=True, slots=True)
class Started:
    owner: Former
    start: Start


@dataclass(frozen=True, slots=True)
class SpendingState:
    today: SpanState
    week: SpanState
    review: SpanState | None
    unknown_models: tuple[str, ...]
    models: tuple[str, ...]
    starts: tuple[Started, ...] = ()
    """Wer am meisten las, steht vorn."""
    baselines: tuple[tuple[Former | None, Baseline], ...] = ()
    """Die neuesten, mit dem, dem die Sitzung gehört."""
    cards: tuple[tuple[Former | None, CardSpending, Consumption | None], ...] = ()
    """Mit dem, der zuletzt daran saß, und was sie kostete; `None`, wenn Tokens fehlen."""


def by_person(
    office: str,
    spending: OfficeSpending,
    known: Mapping[str, Former],
    doubts: Mapping[str, Doubt],
) -> SpendingState:
    def shares(span: Span) -> SpanState:
        if too_small(doubts, office, span.sessions, span.since):
            return SpanState(span.since, None)
        return _shares(span, known)

    def spoiled(card: CardSpending) -> bool:
        """Von wann genau die Tokens fehlen, weiß niemand. Also zählt jeder Zweifel danach."""
        return any(
            doubt.spoils(since) and session in known and known[session].person == person
            for person, since in card.stints
            for session, doubt in doubts.items()
        )

    baselines = [each for each in spending.baselines if each.session not in doubts]
    owners = {owner.person: owner for owner in known.values()}
    return SpendingState(
        today=shares(spending.today),
        week=shares(spending.week),
        review=shares(spending.review) if spending.review else None,
        unknown_models=spending.unknown_models,
        models=spending.models,
        starts=tuple(
            Started(known[start.session], start)
            for start in sorted(spending.starts, key=lambda each: -each.read)
            if start.session in known and start.session not in doubts
        ),
        baselines=tuple((known.get(each.session), each) for each in baselines[:BASELINES_SHOWN]),
        cards=tuple(
            (owners.get(each.person), each, None if spoiled(each) else each.consumption)
            for each in spending.cards
        ),
    )


def newest(cards: Sequence[CardSpending]) -> tuple[CardSpending, ...]:
    """In der Reihenfolge, in der sie dastehen."""
    running = [card for card in cards if card.ended is None]
    ended = [(card.ended, card.number, card) for card in cards if card.ended]
    ended.sort(key=lambda row: row[:2], reverse=True)
    return (*running, *(card for _, _, card in ended))[:CARDS_SHOWN]


def _shares(span: Span, known: Mapping[str, Former]) -> SpanState:
    owners: dict[str | None, Former | None] = {}
    parts: dict[str | None, Consumption] = {}
    for session, consumption in span.sessions.items():
        owner = known.get(session)
        key = owner.person if owner else None
        owners[key] = owner
        parts[key] = parts.get(key, Consumption()) + consumption
    shares = [Share(owners[key], consumption) for key, consumption in parts.items()]
    shares.sort(key=lambda share: (share.owner is None, -share.consumption.weighted))
    return SpanState(span.since, tuple(shares))
