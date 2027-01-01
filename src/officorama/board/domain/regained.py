"""Meetings, Änderungen und Beiträge, die nach einem Verlust von `board.db` aus der Sicherung
dazukommen (docs/adr/0077-meeting-mit-moderator.md).

Ein neues Board zählt wieder von vorn. Dieselbe Nummer heißt darum nicht, dass es dasselbe ist: Was
zurückkommt, bekommt notfalls eine neue, und was darauf zeigt, zieht mit.
"""

from collections.abc import Collection, Hashable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import count

from officorama.board.domain.meetings import Meeting, Stage
from officorama.board.domain.observations import Observation
from officorama.board.domain.reforms import Reform


@dataclass(frozen=True, slots=True)
class Findings:
    meetings: Sequence[Meeting] = ()
    reforms: Sequence[Reform] = ()
    observations: Sequence[Observation] = ()


@dataclass(frozen=True, slots=True)
class _Numbers:
    today: Mapping[int, int]
    """Von der Nummer in der Sicherung zu der am Board."""
    returning: frozenset[int]
    """Die Nummern in der Sicherung, die am Board fehlen."""

    def of(self, number: int | None) -> int | None:
        return None if number is None else self.today.get(number)


def regained(saved: Findings, now: Findings, left_out: Collection[int]) -> Findings:
    """Was am Board fehlt. Was schon dasteht, bleibt, nur ist ein Beitrag nicht mehr offen, wenn die
    Änderung zurückkommt, die daraus wurde. Ist eine Nummer im Wissen inzwischen etwas anderes
    (`left_out`), zeigt der Beitrag nicht mehr dorthin."""
    # Was damals gerade lief, ist lange vorbei.
    held = [each for each in saved.meetings if each.stage is not Stage.RUNNING]
    meetings = _numbers(
        [(each.number, each.begun) for each in held],
        [(each.number, each.begun) for each in now.meetings],
    )
    reforms = _numbers(_reform_keys(saved), _reform_keys(now))
    observations = _numbers(_observation_keys(saved), _observation_keys(now))
    back = tuple(
        replace(
            each,
            number=observations.today[each.number],
            insight=None if each.insight in left_out else each.insight,
            reform=reforms.of(each.reform),
        )
        for each in saved.observations
        if each.number in observations.returning
    )
    settled = {
        observations.of(each.number): reforms.of(each.reform)
        for each in saved.observations
        if each.reform in reforms.returning
    }
    return Findings(
        meetings=tuple(
            _meeting(each, meetings, reforms) for each in held if each.number in meetings.returning
        ),
        reforms=tuple(
            _reform(each, meetings, reforms, observations)
            for each in saved.reforms
            if each.number in reforms.returning
        ),
        observations=back
        + tuple(
            replace(each, reform=settled[each.number])
            for each in now.observations
            if each.number in settled and each.is_open
        ),
    )


def _numbers(
    saved: Sequence[tuple[int, Hashable]], now: Sequence[tuple[int, Hashable]]
) -> _Numbers:
    """Je Nummer, woran man es erkennt. Ist die Nummer vergeben, ist es die nächste freie."""
    there = {key: number for number, key in now}
    taken = {number for number, _ in now}
    returning = frozenset(number for number, key in saved if key not in there)
    free = count(max(taken | returning, default=0) + 1)
    return _Numbers(
        {
            number: there[key] if key in there else next(free) if number in taken else number
            for number, key in saved
        },
        returning,
    )


def _reform_keys(findings: Findings) -> list[tuple[int, Hashable]]:
    """Aus einem Meeting kommt höchstens eine, und zwei beginnen nie zugleich. Ihr eigener Beginn
    und ihre Worte ändern sich noch. In `PRUEFUNG.md` steht dieselbe Änderung manchmal zu mehreren
    Rückblicken."""
    begun: dict[int, datetime] = {each.number: each.begun for each in findings.meetings}

    def key(reform: Reform) -> Hashable:
        if reform.rule:
            return begun[reform.rule.meeting]
        return reform.change, reform.since, reform.filed and reform.filed.round

    return [(each.number, key(each)) for each in findings.reforms]


def _observation_keys(findings: Findings) -> list[tuple[int, Hashable]]:
    return [(each.number, (each.by.id, each.at, each.text)) for each in findings.observations]


def _meeting(meeting: Meeting, meetings: _Numbers, reforms: _Numbers) -> Meeting:
    return replace(
        meeting,
        number=meetings.today[meeting.number],
        looks=tuple(replace(each, number=reforms.today[each.number]) for each in meeting.looks),
        reform=reforms.of(meeting.reform),
    )


def _reform(reform: Reform, meetings: _Numbers, reforms: _Numbers, observed: _Numbers) -> Reform:
    rule = reform.rule
    if rule:
        rule = replace(
            rule,
            meeting=meetings.today[rule.meeting],
            sources=tuple(observed.today[each] for each in rule.sources),
        )
    return replace(reform, number=reforms.today[reform.number], rule=rule)
