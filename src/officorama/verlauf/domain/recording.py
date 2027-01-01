"""Was das Büro selbst aufschreibt, weil es sonst nirgends steht: Zustände, Last, Nachrichten.

Verdichtet auf Minuten. Protokolle speichern wir nie, von einer Nachricht nur den Anfang.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import blake2b

from officorama.shared.language import SpokenError
from officorama.shared.texts import mended
from officorama.sitzungen.domain.tools import shorten

GAP = timedelta(seconds=10)
"""Liegt mehr zwischen zwei Blicken, hat der PC geschlafen. Diese Zeit zählt nicht."""
MACHINE = "Rechner"  # kein Text: So steht er in der Datenbank.
WHOLE = ""
"""Statt eines Programms: alles, was zu der Zeile gehört."""


_EPOCH = datetime.fromtimestamp(0, UTC)
_ID = re.compile(r"([0-9]{1,17})-[0-9a-f]{16}")


class HistoryError(SpokenError):
    """Der Verlauf lässt sich nicht lesen oder schreiben."""


@dataclass(frozen=True, slots=True)
class Load:
    cpu: float
    ram_mb: float
    gpu: float
    vram_mb: float = 0.0


@dataclass(frozen=True, slots=True)
class LoadRow:
    """Eine Person, ein Rest wie „Übriges“ oder der Rechner im Ganzen."""

    subject: str
    """Kennung der Person, sonst der Name der Zeile."""
    program: str
    load: Load


@dataclass(frozen=True, slots=True)
class Present:
    person: str
    project: str
    name: str
    condition: str


@dataclass(frozen=True, slots=True)
class Said:
    at: datetime
    project: str
    sender: str
    recipient: str
    text: str
    """Im Verlauf nur der Anfang, siehe `beginning`."""

    @property
    def id(self) -> str:
        """Bei derselben Nachricht immer dieselbe. Vorn steht die Zeit: So findet man sie wieder,
        ohne alle durchzusehen."""
        parts = "\0".join((self.sender, self.recipient, self.text))
        digest = blake2b(parts.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()
        return f"{(self.at - _EPOCH) // timedelta(microseconds=1)}-{digest}"

    @property
    def cut(self) -> bool:
        """Es fehlt etwas. Eine kurze Nachricht steht ganz da, nur ohne ihre Zeilenumbrüche."""
        return self.text.endswith("…")

    def is_beginning_of(self, text: str) -> bool:
        return beginning(text) == self.text


def beginning(text: str) -> str:
    """So viel von einer Nachricht wird aufgeschrieben."""
    return mended(shorten(text))


def moment_in(message: str) -> datetime | None:
    """Wann die Nachricht mit dieser Kennung geschrieben wurde; `None`, wenn es keine ist."""
    found = _ID.fullmatch(message)
    return _EPOCH + timedelta(microseconds=int(found[1])) if found else None


class MarkKind(StrEnum):
    COMMIT = "commit"
    COMPACTION = "zusammenfassung"
    MEETING = "meeting"
    DONE = "fertig"
    QUESTION = "frage"
    """Eine Frage vom Board. Aus der Zeit davor stehen hier auch welche aus `AUFGABEN.md`."""
    WARNING = "warnung"


@dataclass(frozen=True, slots=True)
class Mark:
    """Etwas, das zu einem Zeitpunkt geschah."""

    at: datetime
    """Bei `DONE`, `QUESTION` und `WARNING`: wann das Büro es zum ersten Mal sah."""
    project: str
    """Leer, wenn es den ganzen PC betrifft."""
    kind: MarkKind
    key: str
    """Woran man dieselbe Sache wiedererkennt, auch nach einem Neustart."""
    person: str | None
    """`None` heißt: das Team, oder niemand weiß es."""
    text: str
    again: bool = False
    """Dieselbe Sache geschah noch einmal: Jetzt gelten die neue Zeit und Person."""

    def seen_again(self, later: Mark) -> Mark:
        """Was gilt, wenn das Büro dieselbe Sache später noch einmal sieht.

        Eine bekannte Person bleibt: Ist sie gegangen, weiß der Stand niemanden mehr oder nennt,
        wer inzwischen in ihrem Worktree arbeitet.
        """
        if later.again:
            return later
        return replace(self, person=self.person or later.person, text=later.text)


@dataclass(frozen=True, slots=True)
class Look:
    """Ein Blick ins Büro."""

    at: datetime
    people: tuple[Present, ...] = ()
    loads: tuple[LoadRow, ...] = ()
    """Leer, wenn gerade nichts gemessen ist."""


@dataclass(frozen=True, slots=True)
class Stretch:
    """So lange war jemand ohne Unterbrechung in einem Zustand."""

    person: str
    condition: str
    begin: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class Footprint:
    """Was jemand über eine längere Zeit im Schnitt an Arbeitsspeicher brauchte."""

    person: str
    seconds: float
    """So lange wurde gemessen."""
    ram_mb: float


@dataclass(frozen=True, slots=True)
class MinuteLoad:
    minute: datetime
    subject: str
    program: str
    seconds: float
    """So viel der Minute lief es."""
    load: Load
    """Im Mittel über diese Zeit."""


@dataclass(frozen=True, slots=True)
class Chapter:
    """Was auf einmal gespeichert wird, etwa jede Minute."""

    people: tuple[Present, ...]
    stretches: tuple[Stretch, ...]
    """Auch angefangene: Mit demselben Beginn ersetzt eine längere die kürzere."""
    loads: tuple[MinuteLoad, ...]


class Notebook:
    """Fasst Blicke zusammen, bis eine Minute voll ist."""

    def __init__(self) -> None:
        self._last: datetime | None = None
        self._people: dict[str, Present] = {}
        self._open: dict[str, Stretch] = {}
        self._closed: list[Stretch] = []
        self._sums: defaultdict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0] * 5)

    def add(self, look: Look) -> Chapter | None:
        """Liefert, was zu speichern ist, wenn mit diesem Blick eine neue Minute beginnt."""
        full = None
        if self._last and _minute(look.at) != _minute(self._last):
            full = self.take()
        passed = look.at - self._last if self._last else GAP * 2
        if not timedelta() <= passed <= GAP:
            self._closed += self._open.values()
            self._open = {}
            passed = timedelta()
        self._follow(look)
        for row in look.loads:
            sums = self._sums[row.subject, row.program]
            seconds = passed.total_seconds()
            load = row.load
            parts = (1.0, load.cpu, load.ram_mb, load.gpu, load.vram_mb)
            for index, part in enumerate(parts):
                sums[index] += part * seconds
        self._last = look.at
        return full

    def take(self) -> Chapter | None:
        """Alles seit dem letzten Mal; `None`, wenn es nichts gibt."""
        if self._last is None:
            return None
        minute = _minute(self._last)
        loads = tuple(
            MinuteLoad(
                minute, subject, program, sums[0], Load(*(each / sums[0] for each in sums[1:]))
            )
            for (subject, program), sums in self._sums.items()
            if sums[0] > 0
        )
        stretches = (*self._closed, *self._open.values())
        chapter = Chapter(tuple(self._people.values()), stretches, loads)
        self._closed = []
        self._sums.clear()
        self._people = {}
        return chapter

    def _follow(self, look: Look) -> None:
        here = {each.person: each for each in look.people}
        self._people |= here
        for person, stretch in tuple(self._open.items()):
            until = replace(stretch, end=look.at)
            if person in here and here[person].condition == stretch.condition:
                self._open[person] = until
            else:
                self._closed.append(until)
                del self._open[person]
        for person, present in here.items():
            if person not in self._open:
                self._open[person] = Stretch(person, present.condition, look.at, look.at)


def _minute(at: datetime) -> datetime:
    return at.replace(second=0, microsecond=0)
