"""Was in einem Protokoll steht, übersetzt aus den Zeilen von Claude Code.

`Event` ist etwas, das geschehen ist und das andere erfahren wollen. Die übrigen Einträge ändern
nur, was wir über die Sitzung wissen.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from officorama.shared.language import Sentence
from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.tokens import Tokens

QUESTION = "AskUserQuestion"
"""Das Werkzeug, mit dem eine Sitzung den Nutzer fragt. Ohne Ergebnis wartet sie auf ihn."""


@dataclass(frozen=True, slots=True)
class ToolStarted:
    at: datetime
    call: str
    """Kennung des Aufrufs. Er steht oft zweimal im Protokoll, zählt aber einmal."""
    tool: str
    activity: Activity
    sentence: str | Sentence
    helper: str | None = None
    """Kennung des Helfers, wenn nicht die Sitzung selbst das Werkzeug benutzt."""
    answer: str | None = None
    """Zu welcher Antwort des Modells der Aufruf gehört, falls die Zeile es sagt."""
    asks: str = ""
    """Bei einer Rückfrage alle ihre Fragen, ganz. `sentence` ist nur der Anfang der ersten."""
    which: str = ""
    """Bei einem Skill oder Helfer sein Name, wie die Sitzung ihn nannte."""
    tidies: bool = False
    """Er löscht Dateien oder räumt Branches weg."""
    given: int = field(default=0, compare=False)
    """Prüfsumme der Eingabe. Sie erkennt denselben Aufruf wieder, gilt aber nur in diesem Lauf."""


@dataclass(frozen=True, slots=True)
class ToolFinished:
    at: datetime
    call: str
    failed: bool = False
    cancelled: bool = False
    """Vom Nutzer abgebrochen oder abgelehnt. Das ist kein Fehlschlag."""
    error: str = ""
    """Der Anfang der Fehlermeldung; leer, wenn der Aufruf nicht gescheitert ist."""
    task: str = ""
    """Kennung, unter der sein Befehl im Hintergrund weiterläuft."""
    over: tuple[str, ...] = ()
    """Kennungen von Befehlen, die laut dem Ergebnis nicht mehr laufen."""


@dataclass(frozen=True, slots=True)
class MessageSent:
    at: datetime
    call: str
    to: str
    """Name oder Adresse, so wie die Sitzung sie angegeben hat; ist der Name hinter der Adresse
    bekannt, der Name."""
    summary: str
    text: str
    """Leer, wenn die Nachricht kein Text ist, sondern eine Meldung zwischen Programmen."""
    recipient: str | None = None
    """Kennung der laufenden Sitzung, die gemeint ist; `None`, wenn es keine oder nicht genau eine
    ist."""


@dataclass(frozen=True, slots=True)
class MessageReceived:
    at: datetime
    name: str
    address: str
    text: str


@dataclass(frozen=True, slots=True)
class UserWrote:
    at: datetime
    text: str
    meanwhile: bool = False
    """Während der Zug noch lief: Er hat eingegriffen."""


@dataclass(frozen=True, slots=True)
class Compacted:
    at: datetime
    tokens: int | None
    """So voll war der Kontext, als die Zusammenfassung begann."""


class Ending(StrEnum):
    DONE = "fertig"
    INTERRUPTED = "unterbrochen"
    """Der Nutzer hat Esc gedrückt."""
    BROKEN = "abgerissen"
    """Statt einer Antwort kam eine Fehlermeldung der API."""


@dataclass(frozen=True, slots=True)
class TurnEnded:
    at: datetime
    ending: Ending
    helpers: int = 0
    """So viele Helfer arbeiten noch: Der Zug ist zu Ende, die Arbeit nicht."""
    reason: str = ""
    code: str = ""
    """Die Art des Fehlers in den Worten von Claude Code, etwa `rate_limit`, falls bekannt."""


@dataclass(frozen=True, slots=True)
class Woken:
    """Ein Zug beginnt, ohne dass der Nutzer im Terminal oder eine Sitzung geschrieben hat."""

    at: datetime
    text: str = ""
    """Was sie geweckt hat, so wie Claude Code es ihr sagt."""


@dataclass(frozen=True, slots=True)
class Told:
    """Das hat ihr ein Hook mitten im Zug gesagt."""

    at: datetime
    text: str


@dataclass(frozen=True, slots=True)
class Answered:
    """Ein Stück einer Antwort des Modells."""

    at: datetime
    answer: str


@dataclass(frozen=True, slots=True)
class Said:
    """Ein Text der Sitzung an den Nutzer. Eine Antwort besteht oft aus mehreren."""

    at: datetime
    text: str


@dataclass(frozen=True, slots=True)
class Spent:
    """Verbrauch einer Antwort. Er steht in jeder ihrer Zeilen, die mit der größten Summe gilt."""

    at: datetime
    answer: str
    model: str
    tokens: Tokens
    helper: str | None = None
    """Kennung des Helfers, wenn nicht die Sitzung selbst geantwortet hat."""


@dataclass(frozen=True, slots=True)
class Titled:
    title: str
    chosen: bool
    """Vom Nutzer vergeben. Dieser Titel geht dem vor, den Claude Code sich ausdenkt."""


@dataclass(frozen=True, slots=True)
class EffortSet:
    """Steht vor der Antwort, für die sie gilt."""

    effort: str | None
    """`None`, wenn das Modell keine Stufen kennt."""


type Event = (
    ToolStarted | ToolFinished | MessageSent | MessageReceived | UserWrote | Compacted | TurnEnded
)
type Entry = Event | Woken | Told | Answered | Said | Spent | Titled | EffortSet
