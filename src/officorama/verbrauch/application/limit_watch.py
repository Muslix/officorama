"""Merkt sich, wie das Limit gestiegen ist, und sagt daraus voraus, ob es reicht."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.shared.language import Sentence, sentence
from officorama.verbrauch.domain.booking import LedgerError
from officorama.verbrauch.domain.limit import KEPT_POINTS, Limit, Limits, Point, Window, pace
from officorama.verbrauch.ports.gauge import Gauge, Gauged
from officorama.verbrauch.ports.ledger import LimitDiary

AT_LEAST = timedelta(minutes=10)
"""Bleibt der Stand gleich, genügt so oft ein Messpunkt: Auch dass nichts geschah, zählt."""


@dataclass(frozen=True, slots=True)
class Look:
    limits: Limits
    hint: Sentence | None


class LimitWatch:
    def __init__(self, gauge: Gauge, diary: LimitDiary, now: Callable[[], datetime]) -> None:
        self._gauge = gauge
        self._diary = diary
        self._now = now
        self._points: dict[Window, Sequence[Point]] | None = None
        """`None`, solange nicht gelesen."""

    def look(self) -> Look:
        """Wirft `GaugeError`, wenn es keinen Stand gibt."""
        gauged = self._gauge.read()
        hint = None
        try:
            self._remember(gauged)
        except LedgerError as error:
            hint = sentence("limit.forecast", problem=error.why)
        now = self._now()
        points = self._points or {}
        limits = {
            window: Limit(level.percent, level.resets_at, pace(window, points.get(window, ()), now))
            for window, level in gauged.levels.items()
            if level.resets_at > now
        }
        return Look(Limits(limits, gauged.at), hint)

    def _remember(self, gauged: Gauged) -> None:
        if self._points is None:
            self._points = {window: self._diary.points(window) for window in Window}
        for window, level in gauged.levels.items():
            points = self._points[window]
            point = Point(gauged.at, level.percent, level.resets_at)
            if points and not _is_news(point, points[-1]):
                continue
            recent = [each for each in points if each.at > point.at - KEPT_POINTS]
            self._points[window] = [*recent, point]
            self._diary.add(window, point)


def _is_news(point: Point, last: Point) -> bool:
    changed = (point.percent, point.resets_at) != (last.percent, last.resets_at)
    return point.at > last.at and (changed or point.at - last.at >= AT_LEAST)
