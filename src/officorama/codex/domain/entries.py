"""Was im Protokoll eines Codex-Auftrags steht, übersetzt aus den Zeilen von Codex."""

from dataclasses import dataclass
from datetime import datetime

from officorama.shared.language import Sentence
from officorama.sitzungen.domain.helper import Does, Stage


@dataclass(frozen=True, slots=True)
class Tokens:
    """`cached` ist ein Teil von `prompt`, das Nachdenken ein Teil von `output`."""

    prompt: int = 0
    cached: int = 0
    output: int = 0

    @property
    def total(self) -> int:
        return self.prompt + self.output

    def __add__(self, other: Tokens) -> Tokens:
        return Tokens(
            self.prompt + other.prompt, self.cached + other.cached, self.output + other.output
        )


@dataclass(frozen=True, slots=True)
class Level:
    percent: float
    resets_at: datetime


@dataclass(frozen=True, slots=True)
class Limits:
    """Das Limit des Codex-Abos. Es hat mit dem von Claude nichts zu tun."""

    week: Level | None
    five_hours: Level | None
    measured: datetime


@dataclass(frozen=True, slots=True)
class Opened:
    """Die erste Zeile: wer da arbeitet und wo."""

    at: datetime
    job: str
    folder: str
    alone: bool
    """`codex exec`: Der Prozess hat genau diesen Auftrag und endet mit ihm."""
    nested: bool
    """Ein Helfer von Codex selbst."""


@dataclass(frozen=True, slots=True)
class Equipped:
    at: datetime
    model: str
    effort: str | None


@dataclass(frozen=True, slots=True)
class TurnBegan:
    at: datetime


@dataclass(frozen=True, slots=True)
class TurnEnded:
    at: datetime
    stage: Stage
    words: str = ""
    """Die letzte Antwort oder die Fehlermeldung, falls die Zeile sie nennt."""


@dataclass(frozen=True, slots=True)
class Tasked:
    at: datetime
    text: str


@dataclass(frozen=True, slots=True)
class Said:
    at: datetime
    text: str


@dataclass(frozen=True, slots=True)
class CallBegan:
    at: datetime
    call: str
    does: Does
    sentence: Sentence


@dataclass(frozen=True, slots=True)
class CallEnded:
    at: datetime
    call: str


@dataclass(frozen=True, slots=True)
class Counted:
    """Zählt von Anfang an zusammen. `None` ist, was die Zeile nicht sagt."""

    at: datetime
    tokens: Tokens | None
    limits: Limits | None


@dataclass(frozen=True, slots=True)
class Skipped:
    """Hier fehlt uns ein Stück des Protokolls."""

    at: datetime
    """Die letzte Zeile davor."""


type Entry = (
    Opened
    | Equipped
    | TurnBegan
    | TurnEnded
    | Tasked
    | Said
    | CallBegan
    | CallEnded
    | Skipped
    | Counted
)
