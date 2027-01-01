"""Der Feierabend eines Büros: wer Bescheid bekam und bis wann (docs/adr/0049-feierabend.md).

Er steht in den Einstellungen des Büros und gilt darum auch nach einem Neustart.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

LEAST, USUAL, MOST = 5, 30, 240
"""So viele Minuten gibt der Nutzer allen."""
MORE = timedelta(minutes=15)
"""So viel kommt mit „noch 15 Minuten“ dazu, und so lange hat, wer nur noch sichern soll."""
EXPIRES = timedelta(hours=16)
"""Danach ist ein anderer Tag. Wer dann da ist, soll nicht mehr nach Hause."""


@dataclass(frozen=True, slots=True)
class Told:
    """Jemand, für den der Feierabend gilt."""

    asked: datetime
    """Was er danach übergab, zählt."""
    until: datetime
    text: str = ""
    """Das soll er lesen. Leer: Er war schon fertig, niemand weckt ihn."""
    said: datetime | None = None
    """Seit wann er das lesen soll."""
    letter: str | None = None
    """Unter dieser Kennung liegt es in seinem Briefkasten; `None`, solange es dort noch fehlt."""
    hurried: bool = False
    """Er soll nur noch den Zwischenstand sichern."""
    without: bool = False
    """Er bleibt, und niemand wartet auf ihn: Der Nutzer macht ohne ihn weiter oder hat ihn nach
    dem Gehen zurückgeholt."""
    gone: bool = False
    """Seine Sitzung ist zu Ende. Kommt er wieder, soll ihn das Büro nicht gleich beenden."""

    heard: bool = False
    """Er las schon eine Nachricht davon, `letter` ist eine spätere."""
    for_meeting: bool = False
    """`text` bittet ihn um seinen Teil am Meeting. Fällt es aus, gilt er nicht mehr."""

    @property
    def unsent(self) -> bool:
        return self.text != "" and self.letter is None and not self.without


class MeetingStage(StrEnum):
    """Die Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    WAITING = "wartet"
    """Noch hat nicht jeder übergeben."""
    CHECKING = "prueft"
    """Einer wertet aus, was am Board steht."""
    HELD = "gehalten"
    SKIPPED = "ausgefallen"
    """Der Nutzer wollte es so."""
    FAILED = "gescheitert"


_OPEN = (MeetingStage.WAITING, MeetingStage.CHECKING)


@dataclass(frozen=True, slots=True)
class Meeting:
    """Das Meeting am Schluss. Solange es offen ist, geht niemand von selbst nach Hause."""

    since: datetime
    """Seit wann es so weit ist, wie `stage` sagt."""
    stage: MeetingStage = MeetingStage.WAITING
    round: int = 0
    """Seine Nummer am Board; 0, solange es nicht begann."""
    examiner: str | None = None
    """Kennung dessen, der es leitet, sobald er da ist."""
    hired: bool = False
    """Das Büro hat ihn nur dafür bestellt. Ob er kommt, sagt erst `examiner`."""
    why: str = ""
    """Woran es scheiterte, so wie der Nutzer es las."""

    @property
    def is_open(self) -> bool:
        return self.stage in _OPEN


@dataclass(frozen=True, slots=True)
class Evening:
    begun: datetime
    home: bool
    """Wer fertig ist, geht nach Hause: Das Büro beendet seine Sitzung."""
    told: Mapping[str, Told]
    """Je Person."""
    over: datetime | None = None
    """Seit wann alle gegangen sind, auf die jemand wartete."""
    stays: tuple[str, ...] = ()
    """Wer danach noch da war. Kommt jemand dazu, beginnt etwas Neues."""
    meeting: Meeting | None = None
    """`None`: Der Nutzer wollte heute keines."""

    @property
    def sends_home(self) -> bool:
        """Ob jetzt geht, wer fertig ist. Bis nach dem Meeting bleiben alle: So lässt sich noch
        jemand etwas fragen."""
        return self.home and not (self.meeting and self.meeting.is_open)

    def telling(self, person: str, told: Told) -> Evening:
        return replace(self, told={**self.told, person: told})

    def forgetting(self, person: str) -> Evening:
        return replace(self, told={key: told for key, told in self.told.items() if key != person})
