"""Meetings und Änderungen von früher, die der Nutzer aus `RUECKBLICK.md` und `PRUEFUNG.md`
übernimmt (docs/spec.md, Abschnitt 7.1).

Danach stehen sie bei denen vom Board. Woran man die Meetings erkennt: Gehalten sind sie, aber
niemand am Board hat sie geleitet.
"""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from officorama.board.domain.actors import USER
from officorama.board.domain.meetings import Meeting, Stage
from officorama.board.domain.reforms import Filed, Reform, next_number

_APART = timedelta(seconds=1)
"""Zwei beginnen nie zugleich: Daran erkennt man eines nach einem Verlust wieder."""


@dataclass(frozen=True, slots=True)
class FiledRound:
    """Eine Runde aus der Datei, wie sie am Board stehen soll."""

    number: int
    held: datetime
    summary: str
    change: str = ""
    """Was sie beschloss, in ihren eigenen Worten."""


def is_filed(meeting: Meeting) -> bool:
    return meeting.stage is Stage.HELD and meeting.moderator is None


def former_meetings(
    rounds: Iterable[FiledRound],
    known: Sequence[Meeting],
    reforms: Sequence[Reform],
    origins: Mapping[int, int],
) -> tuple[tuple[FiledRound, Meeting], ...]:
    """Was davon am Board fehlt oder dort älter ist. Jedes behält seine Nummer, solange dort kein
    anderes Meeting so heißt, und liegt vor allen, die am Board waren.

    `origins`: je Meeting die Runde, aus der es kam, soweit das Board es noch weiß."""
    rounds = sorted(rounds, key=lambda each: each.number)
    here = _already_here(rounds, [each for each in known if is_filed(each)], origins)
    taken = {each.number for each in known}
    found: list[tuple[FiledRound, Meeting]] = []
    for each in rounds:
        old = here.get(each.number)
        if old is None:
            number = max(taken) + 1 if each.number in taken else each.number
            taken.add(number)
            new = Meeting(number, each.held, Stage.HELD, each.held, None)
        else:
            new = old
        new = replace(new, summary=each.summary, reform=_decided(each, reforms))
        if new != old:
            found.append((each, new))
    placed = _in_order([new for _, new in found], known)
    return tuple(zip([each for each, _ in found], placed, strict=True))


def _decided(each: FiledRound, reforms: Iterable[Reform]) -> int | None:
    """Die Änderung dieser Runde. Zu einer Runde kann es mehrere geben: Dann gilt ihr Wortlaut."""
    mine = (one for one in reforms if one.filed and one.filed.round == each.number)
    said = (one.number for one in mine if not each.change or same_words(one.change, each.change))
    return next(said, None)


def former_changes(
    rows: Iterable[Filed],
    rounds: Iterable[FiledRound],
    known: Sequence[Reform],
    meetings: Iterable[Meeting],
    origins: Mapping[int, int],
) -> tuple[Reform, ...]:
    """Welche Änderungen am Board fehlen oder dort älter sind."""
    # Steht dieselbe Zeile zweimal da, gilt die untere.
    fresh = list({(row.round, row.change): row for row in rows if row.change}.values())
    left = {each.number: each.filed for each in known if each.filed}
    found: dict[int, Filed] = {}
    for same in (_exactly, _nearly, _without_number):
        for row in tuple(fresh):
            number = next((number for number, old in left.items() if same(old, row)), None)
            if number is not None:
                found[number] = _together(left.pop(number), row)
                fresh.remove(row)
    for number, row in _reworded(fresh, rounds, left, meetings, origins):
        found[number] = row
        fresh.remove(row)
    grown = (
        replace(each, change=found[each.number].change, filed=found[each.number])
        for each in known
        if each.number in found and found[each.number] != each.filed
    )
    new = (
        Reform(number, row.change, USER, None, filed=row)
        for number, row in enumerate(fresh, next_number(known))
    )
    return (*grown, *new)


def same_words(one: str, other: str) -> bool:
    """Leerraum und ein Punkt am Ende machen keinen anderen Satz."""
    return _bare(one) == _bare(other)


def _bare(text: str) -> str:
    return " ".join(text.split()).rstrip(". ")


def _exactly(old: Filed, row: Filed) -> bool:
    return (old.round, old.change) == (row.round, row.change)


def _nearly(old: Filed, row: Filed) -> bool:
    return old.round == row.round and same_words(old.change, row.change)


def _without_number(old: Filed, row: Filed) -> bool:
    return None in (old.round, row.round) and same_words(old.change, row.change)


def _together(old: Filed, row: Filed) -> Filed:
    """Was am Board schon mehr weiß als die Datei, bleibt: Fehlt dort die Zeile aus `PRUEFUNG.md`,
    sagt der Rückblick nichts über ihre Zahlen."""
    number = old.round if row.round is None else row.round
    if _is_measured(row):
        return replace(row, round=number)
    return replace(old, round=number, change=row.change)


def _is_measured(row: Filed) -> bool:
    return any((row.measure, row.before, row.after, row.verdict))


def _reworded(
    fresh: Sequence[Filed],
    rounds: Iterable[FiledRound],
    left: Mapping[int, Filed],
    meetings: Iterable[Meeting],
    origins: Mapping[int, int],
) -> Iterator[tuple[int, Filed]]:
    """Beschlüsse, die im Rückblick inzwischen anders lauten. Welcher es war, weiß ihr Meeting.

    `left`: übernommene, die so in keiner Datei mehr stehen. Hat eine davon Zahlen, bleibt sie, wie
    sie ist: Die gehören zum alten Wortlaut."""
    rounds = sorted(rounds, key=lambda each: each.number)
    here = _already_here(rounds, [each for each in meetings if is_filed(each)], origins)
    for each in rounds:
        number = here[each.number].reform if each.number in here else None
        old = left.get(number) if number else None
        same = (row for row in fresh if row.round == each.number)
        row = next((row for row in same if same_words(row.change, each.change)), None)
        if number and old and row and old.round == each.number and not _is_measured(old):
            yield number, row


def _already_here(
    rounds: Sequence[FiledRound], filed: Sequence[Meeting], origins: Mapping[int, int]
) -> Mapping[int, Meeting]:
    """Je Runde das Meeting, das sie am Board ist. Kam eines aus einer Sicherung zurück, weiß das
    Board seine Runde nicht mehr. Dann verrät es sein Wortlaut; die Nummer allein zählt erst, wenn
    der zu keiner anderen Runde gehört."""
    here = {origins[each.number]: each for each in filed if each.number in origins}
    left = {each.number: each for each in filed if each.number not in origins}
    for each in rounds:
        same_text = each.number in left and left[each.number].summary == each.summary
        if each.number not in here and same_text:
            here[each.number] = left.pop(each.number)
    for each in rounds:
        same = (number for number, one in left.items() if one.summary == each.summary)
        if each.number not in here and (number := next(same, None)) is not None:
            here[each.number] = left.pop(number)
    for each in rounds:
        if each.number not in here and each.number in left:
            here[each.number] = left.pop(each.number)
    return here


def _in_order(found: Iterable[Meeting], known: Sequence[Meeting]) -> tuple[Meeting, ...]:
    """Die Zeit aus der Datei ist oft nur ungefähr. Vom letzten zum ersten beginnt jedes vor dem
    nächsten."""
    begun = {each.number: each.begun for each in known if is_filed(each)}
    first = min((each.begun for each in known if not is_filed(each)), default=None)
    placed: list[Meeting] = []
    for each in reversed(tuple(found)):
        if each.number not in begun:
            later = [at for number, at in begun.items() if number > each.number]
            limits = [at - _APART for at in (*later, first) if at]
            at = min([each.begun, *limits])
            while at in begun.values():
                at -= _APART
            each = replace(each, begun=at, ended=at)
            begun[each.number] = at
        placed.append(each)
    return tuple(reversed(placed))
