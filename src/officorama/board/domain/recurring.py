"""Karten, die nach einem Zeitplan ans Board kommen (docs/adr/0080-wiederkehrende-karten.md).

Gerechnet wird in Tagen und nach der Uhr an der Wand: So kommt am selben Tag nie eine zweite, auch
wenn die Uhr umgestellt wird.
"""

from calendar import monthrange
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum

from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Card, Column, Contents, Priority, Texts
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rules import Draft, created, receiver
from officorama.board.domain.wording import tidy

MOST_RECURRING = 30
"""So viele wiederkehrende Karten hat ein Büro höchstens."""
_ONE_DAY = timedelta(days=1)


class Every(StrEnum):
    """Die deutschen Werte stehen so in der Schnittstelle."""

    DAY = "tag"
    WEEK = "woche"
    MONTH = "monat"


_DAYS = {Every.DAY: range(1), Every.WEEK: range(1, 8), Every.MONTH: range(1, 32)}


@dataclass(frozen=True, slots=True)
class Schedule:
    every: Every
    day: int = 0
    """Der Wochentag, Montag ist 1, oder der Tag im Monat; 0, wenn sie jeden Tag kommt. Einen 31.
    gibt es nicht in jedem Monat: Dann ist es der letzte Tag."""
    at: time = time(8)

    def falls_on(self, day: date) -> bool:
        match self.every:
            case Every.DAY:
                return True
            case Every.WEEK:
                return day.isoweekday() == self.day
            case _:
                return day.day == min(self.day, monthrange(day.year, day.month)[1])

    def latest(self, now: datetime) -> date:
        """Der letzte Tag, an dem sie schon fällig war."""
        day = now.date() if now.time() >= self.at else now.date() - _ONE_DAY
        while not self.falls_on(day):
            day -= _ONE_DAY
        return day

    def after(self, day: date) -> date:
        """Der erste danach."""
        day += _ONE_DAY
        while not self.falls_on(day):
            day += _ONE_DAY
        return day


@dataclass(frozen=True, slots=True)
class Wanted:
    """Was der Nutzer einträgt: die Karte und wann sie kommt."""

    title: str
    schedule: Schedule
    description: str = ""
    done_when: str = ""
    role: str = ""
    """Leer: Die Leitung verteilt sie."""
    priority: Priority = Priority.NORMAL

    def draft(self) -> Draft:
        """Der Nutzer hat sie mit dem Zeitplan schon beschlossen, darum ist sie keine Idee."""
        texts = Texts(self.title, self.description, self.done_when)
        meant_for = Meant(self.role) if self.role else None
        return Draft(texts, Column.NEXT, self.priority, meant_for)


@dataclass(frozen=True, slots=True)
class Recurring:
    number: int
    """Eigene Nummern, getrennt von denen der Karten."""
    wanted: Wanted
    since: datetime
    """Seit wann es sie gibt. Daran erkennt sie auch eine Sicherung wieder."""
    seen: date
    """Bis zu diesem Tag ist alles erledigt: Danach kommt die nächste."""
    card: int | None = None
    """Die letzte, die ans Board kam."""
    paused: bool = False
    version: int = 1

    @property
    def next_day(self) -> date | None:
        return None if self.paused else self.wanted.schedule.after(self.seen)

    def is_due(self, now: datetime) -> bool:
        return not self.paused and self.wanted.schedule.latest(now) > self.seen


@dataclass(frozen=True, slots=True)
class Seen:
    """Welche der Nutzer vor sich hatte, als er klickte."""

    number: int
    since: datetime
    """Nach einer Sicherung könnte unter der Nummer eine andere stehen."""
    version: int


def seen_among(known: Iterable[Recurring], seen: Seen) -> Recurring:
    """Ein altes Fenster ändert nie, was es noch gar nicht gezeigt hat."""
    for each in known:
        if each.number == seen.number:
            if (each.since, each.version) != (seen.since, seen.version):
                raise RefusedError(Reason.RECURRING_STALE)
            return each
    raise RefusedError(Reason.NO_RECURRING, number=seen.number)


def added(wanted: Wanted, known: Sequence[Recurring], highest: int, now: datetime) -> Recurring:
    """Die erste kommt, wenn der Zeitplan das nächste Mal dran ist, nie sofort. `highest` ist die
    höchste Nummer, die es je gab: Keine wird noch einmal vergeben."""
    wanted = _tidied(wanted)
    _refuse_twin(wanted, known)
    if len(known) >= MOST_RECURRING:
        raise RefusedError(Reason.RECURRING_FULL, limit=MOST_RECURRING)
    return Recurring(highest + 1, wanted, now, wanted.schedule.latest(now))


def changed(old: Recurring, wanted: Wanted, known: Iterable[Recurring], now: datetime) -> Recurring:
    wanted = _tidied(wanted)
    if wanted == old.wanted:
        return old
    _refuse_twin(wanted, (each for each in known if each.number != old.number))
    new = replace(old, wanted=wanted, version=old.version + 1)
    if wanted.schedule == old.wanted.schedule:
        return new
    if old.card is None:
        # Es kam noch keine, also darf sie auch heute noch kommen.
        return replace(new, seen=wanted.schedule.latest(now))
    return _from_now_on(new, now)


def paused(old: Recurring, pause: bool, now: datetime) -> Recurring:
    """Was in der Pause fällig war, kommt danach nicht mehr."""
    if pause == old.paused:
        return old
    new = replace(old, paused=pause)
    return new if pause else _from_now_on(new, now)


def due(each: Recurring, contents: Contents, now: datetime) -> tuple[Recurring, Card | None]:
    """Wie sie danach dasteht und die neue Karte. Wer lange weg war, findet eine, nicht für jede
    Woche eine. `None`: Die letzte ist noch nicht fertig, eine zweite daneben hülfe niemandem."""
    seen = replace(each, seen=each.wanted.schedule.latest(now))
    if is_open(each, contents):
        return seen, None
    card = created(each.wanted.draft(), USER, contents)
    return replace(seen, card=card.number), card


def is_open(each: Recurring, contents: Contents) -> bool:
    """Ob ihre letzte Karte noch auf jemanden wartet."""
    card = contents.cards.get(each.card or 0)
    return card is not None and not card.hidden and card.column is not Column.DONE


def renamed_recurring(each: Recurring, names: Mapping[str, str]) -> Recurring:
    """Heißt die Rolle jetzt anders, ist die Karte weiter für sie."""
    folded = {old.casefold(): name for old, name in names.items()}
    role = folded.get(each.wanted.role.casefold(), each.wanted.role)
    if role == each.wanted.role:
        return each
    return replace(each, wanted=replace(each.wanted, role=role), version=each.version + 1)


def returning_recurring(
    saved: Iterable[Recurring],
    now: Sequence[Recurring],
    removed: Collection[datetime],
    left_out: Collection[int],
    highest: int,
    at: datetime,
) -> tuple[Recurring, ...]:
    """Was in der Sicherung steht und heute fehlt. Hat der Nutzer dieselbe nach einem Verlust schon
    wieder angelegt, gilt die von heute. Was er selbst entfernte (`removed`, wann es entstand),
    bleibt weg. Für die Zeit dazwischen kommt keine Karte nach. `left_out`: Unter
    diesen Nummern hängt inzwischen etwas anderes. `highest` ist die höchste Nummer, die es heute
    je gab."""
    there = {each.since for each in now} | set(removed)
    known = {_same(each.wanted) for each in now}
    missing = [
        each for each in saved if each.since not in there and _same(each.wanted) not in known
    ]
    return tuple(
        _from_now_on(
            replace(
                each, number=highest + place, card=None if each.card in left_out else each.card
            ),
            at,
        )
        for place, each in enumerate(missing, 1)
    )


def relinked_recurring(
    saved: Iterable[Recurring],
    now: Iterable[Recurring],
    left_out: Collection[int],
    exchanged: Collection[int],
) -> tuple[Recurring, ...]:
    """Die von heute, deren letzte Karte nach dem Zurückholen eine andere ist. Sonst wartete eine
    auf eine fremde Karte, oder es kämen zwei gleiche. `left_out`: Diese Nummern bleiben, wie sie
    heute sind. `exchanged`: Unter diesen steht danach eine andere Karte."""
    saved = tuple(saved)
    by_since = {each.since: each for each in saved}
    by_wanted = {_same(each.wanted): each for each in saved}

    def card_of(each: Recurring) -> int | None:
        if each.card in left_out:
            return each.card
        before = by_since.get(each.since) or by_wanted.get(_same(each.wanted))
        if before:
            return None if before.card in left_out else before.card
        return None if each.card in exchanged else each.card

    return tuple(replace(each, card=card) for each in now if (card := card_of(each)) != each.card)


def _from_now_on(each: Recurring, now: datetime) -> Recurring:
    return replace(each, seen=max(each.seen, each.wanted.schedule.latest(now)))


def _tidied(wanted: Wanted) -> Wanted:
    """So geprüft wie die Karte, die daraus wird: Sonst scheiterte sie erst, wenn sie kommt."""
    if wanted.schedule.day not in _DAYS[wanted.schedule.every]:
        raise RefusedError(Reason.RECURRING_DAY)
    draft = wanted.draft()
    texts, meant_for = tidy(draft.texts), receiver(draft.meant_for)
    return replace(
        wanted,
        title=texts.title,
        description=texts.description,
        done_when=texts.done_when,
        role=meant_for.name if meant_for else "",
    )


def _refuse_twin(wanted: Wanted, known: Iterable[Recurring]) -> None:
    """Sonst legte ein doppelter Klick jede Woche zwei an."""
    if any(_same(wanted) == _same(each.wanted) for each in known):
        raise RefusedError(Reason.RECURRING_KNOWN)


def _same(wanted: Wanted) -> object:
    return wanted.title.casefold(), wanted.role.casefold(), wanted.schedule
