from datetime import date, datetime
from typing import Protocol

from officorama.buero.domain.needs import Needs
from officorama.buero.domain.readings import Office, Offices
from officorama.buero.domain.spending import Consumption
from officorama.verlauf.domain.days import Day, Findings, News
from officorama.verlauf.domain.recording import Said


class Daybook(Protocol):
    """Was das Büro aufgeschrieben hat. Aus jedem Thread. Wirft `SourceError`, wenn es gerade nicht
    lesbar ist."""

    def day(self, offices: Offices, day: date) -> Day:
        """Je Büro sein Tag, in derselben Reihenfolge."""
        ...

    def search(self, offices: Offices, words: str) -> Findings:
        """In Nachrichten und Commits."""
        ...

    def commits(self, offices: Offices, card: int) -> Findings:
        """Die Commits, die diese Karte nennen."""
        ...

    def message(self, offices: Offices, message: str) -> Said | None:
        """Die Nachricht mit dieser Kennung (`Said.id`), so weit sie aufgeschrieben ist."""
        ...

    def whole(self, said: Said) -> str | None:
        """Der ganze Text aus dem Protokoll; `None`, wenn er dort nicht mehr zu finden ist. Wirft
        `OSError`, wenn sich das Protokoll gerade nicht lesen lässt."""
        ...

    def news(self, offices: Offices, since: datetime) -> News:
        """Die Marken seitdem, auch die ohne Büro."""
        ...

    def needs(self, office: Office, since: datetime) -> Needs:
        """Was seine Rollen seitdem an Arbeitsspeicher brauchten."""
        ...

    def spent(self, offices: Offices, since: datetime) -> Consumption | None:
        """Alle Büros zusammen; `None`, solange der Verbrauch eines davon unbekannt ist."""
        ...
