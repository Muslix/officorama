"""Das Limit des Kontos und ob es bei diesem Tempo reicht."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.shared.language import SpokenError


class Window(StrEnum):
    """Der Zeitraum, für den ein Limit gilt. Die Namen stehen so in `verbrauch.db`."""

    WEEK = "woche"
    FIVE_HOURS = "fuenf_stunden"


LOOKING_BACK = timedelta(hours=24)
"""Aus dieser Zeit kommt das Tempo: So zählen auch die Pausen und die Nacht."""
ENOUGH_POINTS = 3
ENOUGH_TIME = {Window.WEEK: timedelta(hours=3), Window.FIVE_HOURS: timedelta(minutes=20)}
"""Vorher sagen wir nichts voraus: Aus fünf Minuten Arbeit folgt nichts für eine Woche."""
STALE = timedelta(hours=1)
"""Ist der Stand älter, kann das Konto längst weiter sein."""
KEPT_POINTS = timedelta(days=8)
"""So lange heben wir Stände auf. Nach einem freien Wochenende zählt noch der vom Freitag."""
_SAME_RESET = timedelta(minutes=30)
_NEW_START = 5.0
"""So viele Punkte weniger sind ein Zurücksetzen, weniger als das nur ein alter Wert dazwischen."""
_FULL = 100.0


class GaugeError(SpokenError):
    """Gerade kein Stand."""


class NoGaugeError(GaugeError):
    """Niemand schreibt hier einen Stand auf."""


@dataclass(frozen=True, slots=True)
class Point:
    """Ein gemessener Stand."""

    at: datetime
    percent: float
    resets_at: datetime


@dataclass(frozen=True, slots=True)
class Pace:
    per_hour: float
    """Prozentpunkte."""
    used_up_at: datetime | None
    """`None`, wenn es bei diesem Tempo bis zum Zurücksetzen reicht."""


def pace(window: Window, points: Iterable[Point], now: datetime) -> Pace | None:
    """Rechnet mit den gemessenen Ständen, nicht mit unseren Tokens: Das Limit gilt für das ganze
    Konto, und wie Claude es berechnet, steht nirgends. `None`, wenn sich noch nichts sagen lässt.
    """
    series = _current(sorted(points, key=lambda point: point.at))
    if not series or now >= series[-1].resets_at or now - series[-1].at > STALE:
        return None
    latest = series[-1]
    if latest.percent >= _FULL:
        return Pace(0, latest.at)
    before = [point for point in series if point.at <= now - LOOKING_BACK]
    first = before[-1] if before else series[0]
    used = [point for point in series if point.at >= first.at]
    elapsed = now - first.at
    if len(used) < ENOUGH_POINTS or elapsed < ENOUGH_TIME[window]:
        return None
    per_hour = max(0.0, latest.percent - first.percent) / (elapsed / timedelta(hours=1))
    if per_hour == 0:
        return Pace(0, None)
    left = timedelta(hours=min((_FULL - latest.percent) / per_hour, 24 * 365))
    used_up_at = now + left
    return Pace(per_hour, used_up_at if used_up_at < latest.resets_at else None)


def _current(points: Sequence[Point]) -> list[Point]:
    """Nur die Stände seit dem letzten Zurücksetzen."""
    series: list[Point] = []
    for point in points:
        if series and (
            abs(point.resets_at - series[-1].resets_at) > _SAME_RESET
            or point.percent < series[-1].percent - _NEW_START
        ):
            series.clear()
        series.append(point)
    return series


@dataclass(frozen=True, slots=True)
class Limit:
    percent: float
    resets_at: datetime
    pace: Pace | None


@dataclass(frozen=True, slots=True)
class Limits:
    windows: dict[Window, Limit]
    """Fehlt eines, ist es unbekannt."""
    measured: datetime
