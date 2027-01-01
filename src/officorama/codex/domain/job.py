"""Ein Auftrag an Codex, Eintrag für Eintrag aus seinem Protokoll fortgeschrieben."""

from dataclasses import dataclass, field
from datetime import datetime

from officorama.codex.domain.entries import (
    CallBegan,
    CallEnded,
    Counted,
    Entry,
    Equipped,
    Limits,
    Opened,
    Said,
    Skipped,
    Tasked,
    Tokens,
    TurnBegan,
    TurnEnded,
)
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.helper import Does, Stage

THINKS = sentence("doing.thinks")


@dataclass(frozen=True, slots=True)
class Job:
    id: str
    folder: str
    alone: bool
    nested: bool
    began: datetime
    """In einem Gespräch mit mehreren Aufträgen der Beginn des letzten."""
    last: datetime
    """Seine letzte Zeile, die wir verstanden haben."""
    ended: Stage | None
    """`None`, solange das Protokoll kein Ende nennt. Ob er noch läuft, sagt es nicht."""
    task: str = ""
    model: str = ""
    effort: str | None = None
    does: Does = Does.THINKS
    sentence: Sentence = THINKS
    tokens: Tokens = field(default_factory=Tokens)
    limits: Limits | None = None
    result: str = ""
    busy: bool = False
    """Bei ihm läuft gerade ein Werkzeug."""


@dataclass(slots=True)
class JobLog:
    _opened: Opened | None = None
    _equipped: Equipped | None = None
    _began: datetime | None = None
    _last: datetime | None = None
    _ended: Stage | None = None
    _task: str = ""
    _task_is_old: bool = True
    _said: str = ""
    _open: dict[str, CallBegan] = field(default_factory=dict[str, CallBegan])
    _tokens: Tokens = field(default_factory=Tokens)
    _limits: Limits | None = None

    def add(self, entry: Entry) -> None:
        self._last = max(entry.at, self._last or entry.at)
        match entry:
            case Opened():
                # Ein abgezweigtes Gespräch bringt auch die erste Zeile des alten mit.
                self._opened = self._opened or entry
            case Equipped():
                self._equipped = entry
            case TurnBegan() | TurnEnded() | Skipped():
                self._turn(entry)
            case Tasked():  # Was mitten im Auftrag kommt, ist nur ein Zuruf.
                if self._task_is_old:
                    self._task, self._task_is_old = entry.text, False
            case Said():
                self._said = entry.text
            case CallBegan():
                self._open[entry.call] = entry
            case CallEnded():
                self._open.pop(entry.call, None)
            case Counted():  # pragma: no branch (letzte Art, pyright prüft die Vollständigkeit)
                self._tokens = entry.tokens or self._tokens
                self._limits = entry.limits or self._limits

    def _turn(self, entry: TurnBegan | TurnEnded | Skipped) -> None:
        """Was vor einem fehlenden Stück lief, kann darin geendet haben. War der Auftrag davor schon
        zu Ende, begann dort ein neuer: Von ihm wissen wir nur, dass es danach war."""
        self._open.clear()
        match entry:
            case TurnBegan():
                self._began, self._ended = entry.at, None
                self._task_is_old, self._said = True, ""
            case TurnEnded():
                self._ended, self._said = entry.stage, entry.words or self._said
            case Skipped():  # pragma: no branch (letzte Art, pyright prüft die Vollständigkeit)
                if self._ended:
                    self._began, self._ended = entry.at, None
                    self._task, self._task_is_old, self._said = "", False, ""

    def job(self) -> Job | None:
        """`None`, solange die erste Zeile fehlt oder nicht zu verstehen ist."""
        opened, last = self._opened, self._last
        if opened is None or last is None:
            return None
        call = next(reversed(self._open.values()), None)
        return Job(
            id=opened.job,
            folder=opened.folder,
            alone=opened.alone,
            nested=opened.nested,
            began=self._began or opened.at,
            last=last,
            ended=self._ended,
            task=self._task,
            model=self._equipped.model if self._equipped else "",
            effort=self._equipped.effort if self._equipped else None,
            does=call.does if call else Does.THINKS,
            sentence=call.sentence if call else THINKS,
            tokens=self._tokens,
            limits=self._limits,
            result=self._said,
            busy=call is not None,
        )
