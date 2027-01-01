"""Eine Änderung am Ablauf und ob sie geholfen hat (docs/adr/0053-zahlen-und-aenderungen.md).

Jede Zahl beruht auf Fällen. Wer einen für unpassend hält, nimmt ihn mit einem Grund heraus, und die
Zahl mit allen Fällen bleibt daneben stehen.
"""

import math
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor
from officorama.board.domain.measuring import Measure, MeasuredCard
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rule import Rule
from officorama.board.domain.wording import LONGEST_TITLE, block, line, note
from officorama.shared.language import Sentence, sentence
from officorama.shared.moments import day_of
from officorama.shared.roles import is_examiner

LONGEST_CHANGE = 400
LONGEST_REASON = 1_000
LAST_BEFORE = 20
"""So viele Karten vor der Änderung zählen höchstens. Was noch früher war, vergleicht niemand mehr
mit heute."""
FEW = 5
"""Darunter ist ein Unterschied leicht Zufall. Dieselbe Grenze gilt in `officorama pruefen`."""
NOTICEABLE = 0.1
"""Um diesen Anteil muss es besser sein, sonst hat es nicht geholfen."""
ENOUGH = range(2, 101)


class Better(StrEnum):
    LESS = "weniger"
    MORE = "mehr"


class Side(StrEnum):
    BEFORE = "vorher"
    AFTER = "nachher"
    BETWEEN = "mittendrin"
    """Die Karte war schon in Arbeit, als die Änderung begann. Sie gehört zu keiner Seite."""


class Verdict(StrEnum):
    HELPED = "geholfen"
    NOT_HELPED = "nicht_geholfen"
    UNMEASURABLE = "nicht_messbar"


@dataclass(frozen=True, slots=True)
class OwnCase:
    """Ein Fall, den jemand selbst gezählt hat, etwa ein Test."""

    text: str
    value: float
    at: datetime
    before: bool


@dataclass(frozen=True, slots=True)
class LeftOut:
    """Ein Fall zählt nicht."""

    case: int
    why: str
    who: Actor
    at: datetime


@dataclass(frozen=True, slots=True)
class Hint:
    """Was sich sonst noch geändert hat."""

    text: str
    who: Actor
    at: datetime


@dataclass(frozen=True, slots=True)
class Filed:
    """Eine Zeile aus `PRUEFUNG.md`, Wort für Wort. Fälle dahinter gibt es keine."""

    round: int | None
    """In diesem Rückblick wurde sie beschlossen."""
    change: str
    measure: str = ""
    before: str = ""
    after: str = ""
    verdict: str = ""


@dataclass(frozen=True, slots=True)
class Reform:
    number: int
    """Eigene Zählung: Änderung 3 ist nicht Karte 3."""
    change: str
    by: Actor
    since: datetime | None
    """`None` nur, wenn sie aus der Datei kommt."""
    measure: Measure | None = None
    """Das zählt das Board selbst, je Karte."""
    own: str = ""
    """Sonst, woran man sie misst, in Worten."""
    per: str = ""
    """Je was dann gezählt wird, etwa „Test“."""
    enough: int = FEW
    """Ab so vielen Fällen danach gibt es ein Urteil."""
    better: Better = Better.LESS
    occasions: tuple[OwnCase, ...] = ()
    left_out: tuple[LeftOut, ...] = ()
    hints: tuple[Hint, ...] = ()
    filed: Filed | None = None
    rule: Rule | None = None
    """Nur, wenn ein Meeting sie vorschlug. Was jemand nebenbei eintrug, wird nur gemessen."""


@dataclass(frozen=True, slots=True)
class ReformDraft:
    change: str
    measure: Measure | None = None
    own: str = ""
    per: str = ""
    enough: int = FEW
    better: Better = Better.LESS
    before: tuple[tuple[str, float], ...] = ()
    """Die Fälle davor, je mit ihrem Wert. Das Board kennt sie nur bei `measure` selbst."""
    since: datetime | None = None
    """`None`: ab jetzt."""
    hint: str = ""


@dataclass(frozen=True, slots=True)
class Case:
    id: int
    """Die Nummer der Karte, sonst der wievielte Fall es ist."""
    side: Side
    text: str
    value: float | None
    at: datetime
    card: int | None = None
    left_out: LeftOut | None = None


@dataclass(frozen=True, slots=True)
class Average:
    count: int
    mean: float | None
    """`None` ohne Fälle: Eine 0 hieße, dass jemand null gemessen hat."""


@dataclass(frozen=True, slots=True)
class Half:
    """Vorher oder nachher."""

    everything: Average
    counted: Average
    """Ohne die Fälle, die nicht zählen."""


@dataclass(frozen=True, slots=True)
class Judged:
    reform: Reform
    cases: tuple[Case, ...] = ()
    before: Half = field(default=Half(Average(0, None), Average(0, None)))
    after: Half = field(default=Half(Average(0, None), Average(0, None)))
    verdict: Verdict = Verdict.UNMEASURABLE
    remarks: tuple[Sentence, ...] = ()
    """Was man neben dem Urteil wissen muss."""


VERDICTS = {
    Verdict.HELPED: sentence("measure.helped"),
    Verdict.NOT_HELPED: sentence("measure.not_helped"),
    Verdict.UNMEASURABLE: sentence("measure.unmeasurable"),
}


def judged(reform: Reform, cards: Sequence[MeasuredCard], others: Iterable[Reform] = ()) -> Judged:
    """`others`: alle Änderungen des Büros."""
    if reform.filed:
        return Judged(reform, verdict=verdict_in(reform.filed.verdict))
    cases = cases_of(reform, cards)
    before, after = _half(cases, Side.BEFORE), _half(cases, Side.AFTER)
    verdict = _verdict(reform, before.counted, after.counted)
    whole = _verdict(reform, before.everything, after.everything)
    remarks = (
        *_remarks(reform, cases, before.counted, after.counted),
        *([sentence("measure.with_all", verdict=VERDICTS[whole])] if whole is not verdict else []),
        *_else_changed(reform, cases, cards, others),
    )
    return Judged(reform, cases, before, after, verdict, remarks)


def cases_of(reform: Reform, cards: Sequence[MeasuredCard]) -> tuple[Case, ...]:
    out = {each.case: each for each in reform.left_out}
    if reform.measure is None:
        return tuple(
            Case(
                place,
                Side.BEFORE if each.before else Side.AFTER,
                each.text,
                each.value,
                each.at,
                left_out=out.get(place),
            )
            for place, each in enumerate(reform.occasions, 1)
        )
    found = [
        Case(
            card.number,
            _side(card, card.begun, reform.since),
            card.title,
            card.values[reform.measure],
            card.done,
            card.number,
            out.get(card.number),
        )
        for card in cards
        if card.begun and reform.since and _counts(reform.rule, card, reform.since)
    ]
    earlier = [case for case in found if case.side is Side.BEFORE]
    # Wer einen Fall herausnimmt, soll dafür keinen anderen, älteren hereinbekommen.
    dropped = {case.id for case in earlier[:-LAST_BEFORE]}
    return tuple(case for case in found if case.id not in dropped)


def _counts(rule: Rule | None, card: MeasuredCard, since: datetime) -> bool:
    """Solange sie niemand kennt, gibt es nur ein Vorher. Und was erst fertig wurde, als sie nicht
    mehr galt, sagt nichts über sie."""
    if rule is None:
        return True
    if not rule.measured:
        return card.done <= since
    return rule.ended is None or card.done <= rule.ended


def _side(card: MeasuredCard, begun: datetime, since: datetime) -> Side:
    if card.done <= since:
        return Side.BEFORE
    return Side.AFTER if begun >= since else Side.BETWEEN


def _half(cases: Iterable[Case], side: Side) -> Half:
    here = [case for case in cases if case.side is side]
    return Half(_average(here), _average(case for case in here if not case.left_out))


def _average(cases: Iterable[Case]) -> Average:
    values = [case.value for case in cases if case.value is not None]
    return Average(len(values), math.fsum(values) / len(values) if values else None)


def _verdict(reform: Reform, before: Average, after: Average) -> Verdict:
    if before.mean is None or after.mean is None or after.count < reform.enough:
        return Verdict.UNMEASURABLE
    gain = after.mean - before.mean
    if reform.better is Better.LESS:
        gain = -gain
    enough = NOTICEABLE * before.mean
    # Genau ein Zehntel zählt: 3 minus 2,7 ist für den Rechner ein Hauch weniger als 0,3.
    helped = gain > 0 and (gain >= enough or math.isclose(gain, enough))
    return Verdict.HELPED if helped else Verdict.NOT_HELPED


def _remarks(
    reform: Reform, cases: Sequence[Case], before: Average, after: Average
) -> Iterator[Sentence]:
    if before.mean is None:
        yield sentence("measure.nothing_before")
    if after.count < reform.enough:
        yield sentence("measure.not_yet", have=after.count, need=reform.enough)
    elif min(before.count, after.count) < FEW:
        yield sentence("measure.few", before=before.count, after=after.count)
    if between := sum(case.side is Side.BETWEEN for case in cases):
        yield sentence("measure.between", count=between)
    if missing := sum(case.value is None and case.side is not Side.BETWEEN for case in cases):
        yield sentence("measure.missing", count=missing)


def _else_changed(
    reform: Reform, cases: Sequence[Case], cards: Sequence[MeasuredCard], others: Iterable[Reform]
) -> Iterator[Sentence]:
    """Was das Board selbst sieht. Alles andere schreibt jemand als Hinweis dazu."""
    first = min((case.at for case in cases), default=reform.since)
    for other in others:
        if other.number != reform.number and other.since and first and other.since >= first:
            yield sentence(
                "measure.also",
                number=str(other.number),
                day=day_of(other.since),
                change=other.change,
            )
    sides = {case.card: case.side for case in cases}
    roles: dict[Side, set[str]] = {side: set() for side in Side}
    for card in cards:
        if card.number in sides:
            roles[sides[card.number]] |= card.roles
    if roles[Side.BEFORE]:
        for role in sorted(roles[Side.AFTER] - roles[Side.BEFORE]):
            yield sentence("measure.new_role", role=role)


def proposed(
    draft: ReformDraft,
    known: Sequence[Reform],
    cards: Sequence[MeasuredCard],
    actor: Actor,
    now: datetime,
) -> Reform:
    """Ohne ein Zeichen, an dem man sie misst, und ohne Wert davor gibt es keine."""
    may_examine(actor)
    change = line(draft.change, sentence("measure.field_change"), LONGEST_CHANGE)
    if any(change.casefold() == each.change.casefold() and not each.filed for each in known):
        raise RefusedError(Reason.CHANGE_KNOWN)
    if draft.enough not in ENOUGH:
        raise RefusedError(Reason.ENOUGH, least=ENOUGH[0], most=ENOUGH[-1])
    since = draft.since or now
    if since > now:
        raise RefusedError(Reason.IN_FUTURE)
    own = per = ""
    if draft.measure is None:
        own = line(draft.own, sentence("measure.field_measure"), LONGEST_TITLE)
        per = line(draft.per, sentence("measure.field_per"), LONGEST_TITLE)
    before = () if draft.measure else draft.before
    reform = Reform(
        number=next_number(known),
        change=change,
        by=actor,
        since=since,
        measure=draft.measure,
        own=own,
        per=per,
        enough=draft.enough,
        better=draft.better,
    )
    for text, value in before:
        reform = _with(reform, text, value, since, before=True)
    if _half(cases_of(reform, cards), Side.BEFORE).everything.mean is None:
        raise RefusedError(Reason.NOTHING_BEFORE)
    return with_hint(reform, draft.hint, actor, now) if draft.hint.strip() else reform


def next_number(known: Iterable[Reform]) -> int:
    return max((each.number for each in known), default=0) + 1


def with_case(reform: Reform, text: str, value: float, actor: Actor, at: datetime) -> Reform:
    """Ein Fall seit der Änderung, den jemand selbst gezählt hat."""
    may_examine(actor)
    if reform.measure or reform.filed:
        raise RefusedError(Reason.COUNTS_ITSELF, number=reform.number)
    return _with(reform, text, value, at, before=False)


def _with(reform: Reform, text: str, value: float, at: datetime, *, before: bool) -> Reform:
    text = line(text, sentence("measure.field_case"), LONGEST_TITLE)
    if not (math.isfinite(value) and value >= 0):
        raise RefusedError(Reason.VALUE)
    same = (each for each in reform.occasions if each.before is before)
    if any(each.text.casefold() == text.casefold() for each in same):
        raise RefusedError(Reason.CASE_KNOWN, case=text)
    return replace(reform, occasions=(*reform.occasions, OwnCase(text, value, at, before)))


def without_case(
    reform: Reform, case: int, why: str, cards: Sequence[MeasuredCard], actor: Actor, at: datetime
) -> Reform:
    """`why` leer: Er zählt wieder."""
    may_examine(actor)
    if all(each.id != case for each in cases_of(reform, cards)):
        raise RefusedError(Reason.NO_CASE)
    others = tuple(each for each in reform.left_out if each.case != case)
    why = block(why, sentence("cards.field_reason"), LONGEST_REASON)
    return replace(reform, left_out=(*others, LeftOut(case, why, actor, at)) if why else others)


def with_hint(reform: Reform, text: str, actor: Actor, at: datetime) -> Reform:
    may_examine(actor)
    text = note(text, sentence("measure.field_hint"), LONGEST_REASON)
    if any(each.text == text for each in reform.hints):
        return reform
    return replace(reform, hints=(*reform.hints, Hint(text, actor, at)))


def verdict_in(text: str) -> Verdict:
    """Das Urteil, wie es jemand in der Datei schrieb. Was sich nicht verstehen lässt, wird nicht
    geraten: Die Worte selbst stehen ohnehin daneben."""
    said = re.split(r"[.,;:–(]", text.casefold())[0].split()
    if not _WORKS.intersection(said):
        return Verdict.UNMEASURABLE
    return Verdict.NOT_HELPED if _NOT.intersection(said) else Verdict.HELPED


_WORKS = frozenset({"wirkt", "wirkte", "gewirkt", "geholfen", "hilft", "half"})  # kein Text: Datei.
_NOT = frozenset({"nicht", "nichts", "kaum", "nie", "wenig"})  # kein Text: aus der Datei.


def may_examine(actor: Actor) -> None:
    """Wer misst, baut nicht: Sonst beurteilte jeder seine eigene Änderung."""
    if not (actor.leads or examines(actor)):
        raise RefusedError(Reason.ONLY_EXAMINER)


def examines(actor: Actor) -> bool:
    return is_examiner(actor.role)
