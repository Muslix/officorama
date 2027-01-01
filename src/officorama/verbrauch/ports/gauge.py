"""Woher der Stand des Limits kommt."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.verbrauch.domain.limit import Window


@dataclass(frozen=True, slots=True)
class Level:
    percent: float
    resets_at: datetime


@dataclass(frozen=True, slots=True)
class Gauged:
    levels: Mapping[Window, Level]
    at: datetime


class Gauge(Protocol):
    def read(self) -> Gauged:
        """Wirft `GaugeError`."""
        ...
