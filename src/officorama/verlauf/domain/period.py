"""Ein Zeitraum: Der Anfang gehört dazu, das Ende nicht. So zählt an der Grenze nichts doppelt."""

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, slots=True)
class Period:
    begin: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.begin >= self.end:
            raise ValueError("Der Zeitraum endet, bevor er beginnt")  # kein Text: intern.

    @property
    def length(self) -> timedelta:
        return self.end - self.begin

    def __contains__(self, at: datetime) -> bool:
        return self.begin <= at < self.end

    def seconds_within(self, begin: datetime, end: datetime) -> float:
        """Wie viel von dieser Spanne in den Zeitraum fällt."""
        inside = min(end, self.end) - max(begin, self.begin)
        return max(0.0, inside.total_seconds())

    def before(self) -> Period:
        """Der gleich lange Zeitraum, der genau davor liegt."""
        return Period(self.begin - self.length, self.begin)

    def overlaps(self, other: Period) -> bool:
        return self.begin < other.end and other.begin < self.end
