"""Das Kassenbuch. Alles darin wirft `LedgerError`, wenn es gerade nicht geht."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.verbrauch.domain.booking import Amount, Booking, Sums, Use, Used
from officorama.verbrauch.domain.limit import Point, Window


@dataclass(frozen=True, slots=True)
class Mark:
    """Wie weit ein Protokoll gebucht ist."""

    bookmark: str
    rereads: bool
    """Die nächste Antwort liest den Kontext neu ein."""
    copy: bool
    opens: bool = False
    """Die nächste Antwort ist die erste der Sitzung."""


@dataclass(frozen=True, slots=True)
class Page:
    """Ein gelesenes Stück mit seinen Buchungen."""

    transcript: str
    session: str
    written: datetime
    mark: Mark
    bookings: Sequence[Booking]
    uses: Sequence[Use] = ()
    first: str | None = None
    """Kennung der ersten Antwort der Sitzung, wenn sie in diesem Stück steht."""


@dataclass(frozen=True, slots=True)
class Opened:
    since: datetime
    """Ab hier ist alles gebucht, was die Lesezeichen abdecken."""
    marks: Mapping[str, Mark]
    """Je Protokoll."""


class Ledger(Protocol):
    def open(self, office: str, since: datetime) -> Opened:
        """Reicht das Buch nicht so weit zurück, beginnt es ohne Lesezeichen von vorn."""
        ...

    def book(self, office: str, pages: Sequence[Page]) -> None:
        """Buchungen und Lesezeichen zusammen oder gar nicht. Steht eine Antwort schon da, wird sie
        ergänzt und nicht noch einmal gezählt. Je Protokoll gibt es ein Lesezeichen: Das eines
        anderen Büros gilt danach nicht mehr. Wirft `LedgerError`, wenn das Buch seit `open` neu
        begann."""
        ...

    def sums(self, office: str, since: datetime) -> Sums:
        """Wirft ebenso, wenn das Buch neu begann."""
        ...

    def between(self, office: str, since: datetime, until: datetime | None) -> dict[str, Amount]:
        """Je Sitzung, ohne `until` selbst. Wirft ebenso."""
        ...

    def elsewhere(self, office: str, since: datetime, until: datetime | None) -> frozenset[str]:
        """Sitzungen, die in dieser Zeit in einem anderen Büro antworteten. Wirft ebenso."""
        ...

    def used(self, office: str) -> Used | None:
        """Alles, was gebucht ist; `None`, wenn es für dieses Büro noch kein Buch gibt."""
        ...

    def forget(self, before: datetime) -> None: ...


class LimitDiary(Protocol):
    def points(self, window: Window) -> Sequence[Point]: ...

    def add(self, window: Window, point: Point) -> None:
        """Vergisst dabei, was für keine Vorhersage mehr zählt."""
        ...
