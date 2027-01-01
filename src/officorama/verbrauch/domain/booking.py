"""Was gebucht wird: jede Antwort des Modells genau einmal, mit allem, was sie verbraucht hat.

Eine Antwort steht in mehreren Zeilen und nach dem Fortsetzen oder Abzweigen auch in mehreren
Protokollen. Zusammen gehört, was dieselbe `message.id` trägt (docs/vorbilder.md, ccusage).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from officorama.shared.language import SpokenError
from officorama.sitzungen.domain.events import Compacted, Entry, Spent, ToolStarted
from officorama.sitzungen.domain.tokens import NAMELESS, Tokens, is_known, weighted

KEPT = timedelta(days=30)
"""So lange halten wir Buchungen. Claude Code löscht dann auch die Protokolle."""


class LedgerError(SpokenError):
    """Das Kassenbuch lässt sich gerade nicht benutzen."""


@dataclass(frozen=True, slots=True)
class Booking:
    answer: str
    at: datetime
    model: str
    tokens: Tokens
    rereads: bool = False
    """Die erste Antwort nach einer Zusammenfassung: Sie liest den Kontext neu ein."""

    @property
    def weighted(self) -> float:
        return weighted(self.model, self.tokens)

    @property
    def reread(self) -> float:
        """Was das neue Einlesen gekostet hat, ebenso gewichtet: alles, was nicht im Cache war."""
        if not self.rereads:
            return 0
        fresh = replace(self.tokens, cache_read=0, output=0)
        return weighted(self.model, fresh)

    def merged(self, other: Booking) -> Booking:
        """Dieselbe Antwort, noch einmal gelesen: Es gilt die größte Summe und die früheste Zeit."""
        most = other if other.tokens.total > self.tokens.total else self
        return replace(most, at=min(self.at, other.at), rereads=self.rereads or other.rereads)


def bookings(
    rows: Iterable[Iterable[Entry]], helper: str | None, rereads: bool
) -> tuple[Sequence[Booking], bool]:
    """Die Buchungen aus einem Stück Protokoll und ob danach noch neu eingelesen wird.

    `helper` ist, wessen Protokoll es ist; `rereads` sagt, ob es mit so einer Antwort beginnt.
    """
    found: dict[str, Booking] = {}
    for entry in (entry for row in rows for entry in row):
        if isinstance(entry, Compacted):
            rereads = True
        elif isinstance(entry, Spent):
            own = entry.helper == helper
            booking = Booking(entry.answer, entry.at, entry.model, entry.tokens, rereads and own)
            known = found.get(entry.answer)
            found[entry.answer] = known.merged(booking) if known else booking
            rereads = rereads and not own
    return tuple(found.values()), rereads


@dataclass(frozen=True, slots=True)
class Use:
    """Ein Aufruf eines Werkzeugs."""

    call: str
    at: datetime
    tool: str
    which: str = ""
    """Bei einem Skill oder Helfer sein Name."""


def uses(rows: Iterable[Iterable[Entry]]) -> tuple[Use, ...]:
    return tuple(
        Use(entry.call, entry.at, entry.tool, entry.which)
        for row in rows
        for entry in row
        if isinstance(entry, ToolStarted)
    )


@dataclass(frozen=True, slots=True)
class Used:
    """Wie oft jede Sitzung welches Werkzeug aufrief."""

    since: datetime
    sessions: Mapping[str, Mapping[tuple[str, str], int]]
    """Je Sitzung Werkzeug und Name des Skills oder Helfers."""


@dataclass(frozen=True, slots=True)
class First:
    """Die erste Antwort einer Sitzung: So viel hat sie geladen, bevor sie etwas tat."""

    session: str
    at: datetime
    context: int
    """In Tokens."""


@dataclass(frozen=True, slots=True)
class Amount:
    """Was eine Sitzung in einer Zeit verbraucht hat."""

    answers: int = 0
    weighted: float = 0
    reread: float = 0
    tokens: Tokens = field(default_factory=Tokens)


@dataclass(frozen=True, slots=True)
class Sums:
    sessions: dict[str, Amount] = field(default_factory=dict[str, Amount])
    models: tuple[str, ...] = ()
    """Alle Modelle, die geantwortet haben, das zuletzt benutzte zuerst."""
    firsts: tuple[First, ...] = ()
    """Von Sitzungen, die in dieser Zeit begannen, die neueste zuerst. Es fehlen Abzweigungen: Die
    beginnen mit dem Gespräch einer anderen."""

    @property
    def unknown_models(self) -> tuple[str, ...]:
        """Sie zählen wie Opus 5.6, weil sie nicht in der Preisliste stehen."""
        return tuple(sorted(model or NAMELESS for model in self.models if not is_known(model)))
