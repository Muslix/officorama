"""Ein Helfer: Er bekommt von einer Sitzung einen Auftrag, erledigt ihn und ist wieder weg.

`Does` und `Stage` gelten für alle Helfer, auch für die Aufträge an Codex.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.shared.language import Sentence
from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.events import (
    Ending,
    Said,
    Spent,
    ToolFinished,
    ToolStarted,
    TurnEnded,
)
from officorama.sitzungen.domain.shell import shell_activity

SILENT = timedelta(minutes=10)
"""Schreibt ein Helfer so lange nichts und läuft bei ihm nichts, kommt auch nichts mehr."""
SHELLS = frozenset({"Bash", "PowerShell"})


class Does(StrEnum):
    READS = "liest"
    WRITES = "schreibt"
    RUNS = "fuehrt_aus"
    THINKS = "denkt"
    NOTHING = "nichts"


class Stage(StrEnum):
    WORKING = "arbeitet"
    DONE = "fertig"
    FAILED = "gescheitert"
    """Eine Fehlermeldung hat ihn beendet."""
    ABORTED = "abgebrochen"


def does_in_shell(command: str) -> Does:
    """Was ein Befehl schreibt, ist nur geschätzt. Dass er läuft, stimmt immer."""
    return Does.READS if shell_activity(command) is Activity.READING else Does.RUNS


_ENDINGS = {
    Ending.DONE: Stage.DONE,
    Ending.INTERRUPTED: Stage.ABORTED,
    Ending.BROKEN: Stage.FAILED,
}


@dataclass(frozen=True, slots=True)
class Told:
    """Ein Text an den Helfer: erst sein Auftrag, manchmal später noch etwas."""

    at: datetime
    text: str


type HelperEntry = Told | Said | Spent | ToolStarted | ToolFinished | TurnEnded


@dataclass(frozen=True, slots=True)
class About:
    """Was Claude Code neben das Protokoll des Helfers schreibt."""

    kind: str = ""
    """Die Art, etwa `Explore`."""
    title: str = ""
    """Der Auftrag in ein paar Worten."""


@dataclass(frozen=True, slots=True)
class Subagent:
    id: str
    about: About
    task: str
    """Der ganze Auftrag; leer, wenn er nicht zu lesen war."""
    began: datetime
    last: datetime
    """Seine letzte Zeile, die wir verstanden haben."""
    stage: Stage
    does: Does = Does.THINKS
    sentence: str | Sentence = ""
    """Leer, wenn gerade kein Werkzeug läuft."""
    model: str = ""
    tokens: int | None = None
    """So groß war seine letzte Antwort samt allem, was er dafür las. So zählt auch Claude Code."""
    result: str = ""


@dataclass(slots=True)
class HelperLog:
    """Schreibt Eintrag für Eintrag fort, was wir über einen Helfer wissen."""

    _began: datetime | None = None
    _last: datetime | None = None
    _task: str = ""
    _said: str = ""
    _ended: Stage | None = None
    _model: str = ""
    _tokens: int | None = None
    _open: dict[str, ToolStarted] = field(default_factory=dict[str, ToolStarted])

    def add(self, entry: HelperEntry) -> None:
        self._began = self._began or entry.at
        self._last = max(entry.at, self._last or entry.at)
        match entry:
            case Told(text=text):
                self._task = self._task or text
                self._ended = None
            case Said(text=text):
                self._said = text
            case Spent(model=model, tokens=tokens):
                self._model, self._tokens = model, tokens.total
            case ToolStarted():
                self._open[entry.call] = entry
                self._ended = None
            case ToolFinished():
                self._open.pop(entry.call, None)
            case TurnEnded():  # pragma: no branch (letzte Art, pyright prüft die Vollständigkeit)
                self._open.clear()
                self._ended = _ENDINGS[entry.ending]
                self._said = entry.reason or self._said

    def subagent(
        self, identifier: str, about: About, now: datetime, since: datetime | None
    ) -> Subagent | None:
        """`since` sagt, seit wann der Prozess seiner Sitzung läuft; `None`: Er läuft nicht mehr.
        `None` auch als Antwort, solange nichts Verständliches in der Datei steht."""
        if self._began is None or self._last is None:
            return None
        stage = self._ended or self._without_end(self._last, now, since)
        works = stage is Stage.WORKING
        call = next(reversed(self._open.values()), None) if works else None
        return Subagent(
            id=identifier,
            about=about,
            task=self._task,
            began=self._began,
            last=self._last,
            stage=stage,
            does=_does(call) if works else Does.NOTHING,
            sentence=call.sentence if call else "",
            model=self._model,
            tokens=self._tokens,
            result="" if works else self._said,
        )

    def _without_end(self, last: datetime, now: datetime, since: datetime | None) -> Stage:
        gone = since is None or last < since
        silent = not self._open and now - last > SILENT
        return Stage.ABORTED if gone or silent else Stage.WORKING


def _does(call: ToolStarted | None) -> Does:
    if call is None:
        return Does.THINKS
    if call.tool in SHELLS:
        return Does.READS if call.activity is Activity.READING else Does.RUNS
    return {
        Activity.READING: Does.READS,
        Activity.WRITING: Does.WRITES,
    }.get(call.activity, Does.THINKS)
