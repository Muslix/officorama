"""Ein Tag zum Zurückblättern: wer wann in welchem Zustand war und was geschah."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import Mark, Said, Stretch

MINUTE = timedelta(minutes=1)
PATIENCE = timedelta(minutes=2)
"""Ein kürzeres Loch ist ein Neustart und keine Zeit, in der das Büro zu war."""


@dataclass(frozen=True, slots=True)
class ProjectDay:
    project: str
    stretches: tuple[Stretch, ...] = ()
    """Auf den Tag gekürzt, das Älteste zuerst."""
    said: tuple[Said, ...] = ()
    marks: tuple[Mark, ...] = ()


@dataclass(frozen=True, slots=True)
class Day:
    period: Period
    projects: tuple[ProjectDay, ...]
    recorded: tuple[Period, ...] = ()
    """Wann das Büro lief. Dazwischen weiß niemand, was geschah."""
    first: datetime | None = None
    """Seit wann überhaupt etwas aufgeschrieben ist."""
    names: Mapping[str, str] = field(default_factory=dict[str, str])
    """Je Kennung, wie die Person zuletzt hieß."""


@dataclass(frozen=True, slots=True)
class Findings:
    """Was zu einer Suche passt, das Neueste zuerst."""

    found: tuple[Said | Mark, ...] = ()
    more: bool = False
    """Es gibt noch ältere."""
    names: Mapping[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True, slots=True)
class News:
    """Was seit einem Zeitpunkt geschah."""

    marks: tuple[Mark, ...] = ()
    names: Mapping[str, str] = field(default_factory=dict[str, str])
    """Auch, wer inzwischen gegangen ist."""


def within(stretches: Iterable[Stretch], period: Period) -> tuple[Stretch, ...]:
    cut = (
        replace(each, begin=max(each.begin, period.begin), end=min(each.end, period.end))
        for each in stretches
    )
    return tuple(each for each in cut if each.begin < each.end)


def recorded(
    stretches: Iterable[Stretch], minutes: Iterable[datetime], period: Period
) -> tuple[Period, ...]:
    """Zustände allein reichen nicht: Auch ohne eine einzige Sitzung lief das Büro."""
    spans = [(each.begin, each.end) for each in within(stretches, period)]
    spans += [(minute, min(minute + MINUTE, period.end)) for minute in minutes]
    joined: list[tuple[datetime, datetime]] = []
    for begin, end in sorted(spans):
        if joined and begin - joined[-1][1] <= PATIENCE:
            joined[-1] = joined[-1][0], max(joined[-1][1], end)
        else:
            joined.append((begin, end))
    return tuple(Period(begin, end) for begin, end in joined)


def matching(
    entries: Iterable[Said | Mark], words: str, most: int, names: Mapping[str, str]
) -> Findings:
    """Jedes Wort muss im Text vorkommen, groß oder klein geschrieben, auch mitten in einem Wort."""
    wanted: Sequence[str] = words.casefold().split()
    if not wanted:
        return Findings()
    found = [each for each in entries if all(word in each.text.casefold() for word in wanted)]
    found.sort(key=lambda each: each.at, reverse=True)
    return Findings(tuple(found[:most]), len(found) > most, names)
