"""Wo der Verlauf liegt."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import Chapter, Footprint, Mark, Said, Stretch


@dataclass(frozen=True, slots=True)
class Round:
    """Von einem Meeting bis zum nächsten, mit dem Bericht darüber."""

    project: str
    number: int
    begin: datetime
    end: datetime
    numbers: str | None
    """Der Bericht als JSON; `None` bei der ersten Runde, die das Büro sah: Deren Anfang kennt es
    nicht."""


class Diary(Protocol):
    """Alle hier werfen `HistoryError`."""

    def save(self, chapter: Chapter, messages: Sequence[Said], marks: Sequence[Mark]) -> None:
        """Ganz oder gar nicht. Steht eine Marke schon da, behält sie ihre Zeit, außer sie geschah
        noch einmal."""
        ...

    def forget(self, before: datetime) -> None:
        """Löscht Zustände, Last, Nachrichten und Marken, nie die Zahlen der Runden. Auch welche
        Aufgaben und Fragen schon da waren, bleibt: Sonst wären sie irgendwann wieder neu."""
        ...


class Shelf(Protocol):
    """Zum Zurückblättern. Alle hier werfen `HistoryError`. Der Zeitraum begrenzt, was darin
    beginnt; ein Zustand gehört dazu, wenn er hineinreicht."""

    def names(self) -> Mapping[str, str]:
        """Je Kennung, wie die Person zuletzt hieß."""
        ...

    def first(self) -> datetime | None:
        """Seit wann etwas aufgeschrieben ist; `None`, solange da nichts steht."""
        ...

    def measured(self, period: Period) -> Sequence[datetime]:
        """Jede Minute, in der das Büro lief und maß."""
        ...

    def stretches(self, period: Period, project: str | None = None) -> Sequence[Stretch]:
        """Ohne `project` die aller Projekte."""
        ...

    def said(self, project: str, period: Period) -> Sequence[Said]: ...

    def footprints(self, project: str, period: Period) -> Sequence[Footprint]:
        """Je Person, die in dieser Zeit gemessen wurde."""
        ...

    def marks(self, project: str, period: Period) -> Sequence[Mark]: ...


class RoundArchive(Protocol):
    def rounds(self, project: str) -> Sequence[Round]:
        """Die älteste zuerst."""
        ...

    def keep(self, round_: Round) -> None:
        """Steht die Runde schon da, bleibt sie, wie sie ist."""
        ...
