"""Was wir über eine Sitzung wissen, Eintrag für Eintrag aus ihrem Protokoll fortgeschrieben."""

from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from officorama.shared.language import Sentence
from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.commands import Command, over_in
from officorama.sitzungen.domain.events import (
    QUESTION,
    Answered,
    Compacted,
    EffortSet,
    Ending,
    Entry,
    MessageSent,
    Said,
    Spent,
    Titled,
    Told,
    ToolFinished,
    ToolStarted,
    TurnEnded,
    UserWrote,
    Woken,
)
from officorama.sitzungen.domain.failing import Attempts, Loop

REMEMBERED_CALLS = 200
"""So viele Aufrufe merken wir uns, um die zweite Zeile desselben Aufrufs zu erkennen."""


@dataclass(frozen=True, slots=True)
class Context:
    """Wie voll der Kontext einer Sitzung ist: eine Momentaufnahme ihrer letzten Antwort."""

    tokens: int
    full_at: int | None = None
    """Dort begann die letzte Zusammenfassung; `None`, solange es keine gab."""
    warm_until: datetime | None = None
    """Danach kostet die nächste Antwort einmal den vollen Kontext, weil ihn der Cache vergisst."""


@dataclass(frozen=True, slots=True)
class UsedModel:
    """Womit die letzte Antwort entstand, nicht was jemand eingestellt hat."""

    name: str
    """Die genaue Kennung."""
    effort: str | None
    at: datetime


@dataclass(frozen=True, slots=True)
class Work:
    """Was eine Sitzung gerade tut, soweit es in ihrem Protokoll steht.

    Das Protokoll sagt nicht, ob die Sitzung noch läuft: Wurde sie mitten im Zug beendet, steht hier
    weiter „arbeitet“. Das entscheidet, wer auch die Sitzungsliste kennt.
    """

    working: bool = False
    """Der Zug läuft, oder ein Helfer arbeitet noch."""
    helpers: bool = False
    """Mindestens ein Helfer arbeitet noch, auch wenn der Zug schon zu Ende ist."""
    question: str | Sentence | None = None
    """Die offene Frage an den Nutzer."""
    activity: Activity = Activity.NOTHING
    sentence: str | Sentence = ""
    """Leer, wenn gerade kein Werkzeug läuft."""
    since: datetime | None = None
    """Seit wann Zustand und Tätigkeit so sind."""
    title: str = ""
    model: UsedModel | None = None
    """`None` vor der ersten Antwort."""
    compactions: int = 0
    """Seit dem Einstieg gezählt. Was davor im Protokoll steht, haben wir nicht gelesen."""
    last_turn: TurnEnded | None = None
    """Wie der letzte Zug endete; `None`, solange einer läuft."""
    context: Context | None = None
    """`None` vor der ersten Antwort, auch der ersten nach einer Zusammenfassung."""
    loop: Loop | None = None
    """Gesetzt, solange sie sich in diesem Zug im Kreis dreht."""
    said: datetime | None = None
    """Wann sie dem Nutzer in ihrem letzten Zug zuletzt etwas schrieb; `None`, wenn der Zug
    abgebrochen wurde oder abriss."""
    tidied: datetime | None = None
    """Wann sie zuletzt etwas gelöscht hatte, Dateien oder Branches."""
    commands: tuple[Command, ...] = ()
    """Was sie im Hintergrund begann und wovon noch niemand sagte, dass es zu Ende ist."""


@dataclass(frozen=True, slots=True)
class Heard:
    """Wann eine Sitzung zuletzt etwas von sich hören ließ, sie selbst oder einer ihrer Helfer."""

    at: datetime
    """Als ihr Protokoll zuletzt wuchs, auch um Unverständliches. Ließ es sich nicht lesen, gilt das
    auch: Dann wissen wir nicht, dass sie still ist."""
    last: datetime | None
    """Zeitstempel der spätesten Zeile, die wir verstanden haben."""


class Journal:
    def __init__(self) -> None:
        self._open: dict[str, ToolStarted] = {}
        self._known: deque[str] = deque(maxlen=REMEMBERED_CALLS)
        self._sent: deque[str] = deque(maxlen=REMEMBERED_CALLS)
        self._running = False
        self._helpers = 0
        self._last_turn: TurnEnded | None = None
        self._since: datetime | None = None
        self._title_chosen = ""
        self._title_made = ""
        self._effort: str | None = None
        self._model: UsedModel | None = None
        self._compactions = 0
        self._context: Context | None = None
        self._full_at: int | None = None
        self._warm_for: timedelta | None = None
        self._attempts = Attempts()
        self._said: datetime | None = None
        self._tidied: datetime | None = None
        self._commands: dict[str, Command] = {}

    def add(self, entry: Entry) -> bool:
        """Schreibt den Eintrag fort und sagt, ob er etwas Neues erzählt."""
        before = self._shown()
        if isinstance(entry, UserWrote):
            self._attempts.start_over()  # Jetzt weiß sie etwas Neues.
        new = self._add(entry)
        self._end_commands(entry)
        if not isinstance(entry, Titled | EffortSet) and self._shown() != before:
            self._since = entry.at
        return new

    def work(self) -> Work:
        working, question, activity, sentence = self._shown()
        return Work(
            working=working,
            helpers=self._helpers > 0 or any(call.helper for call in self._open.values()),
            question=question,
            activity=activity,
            sentence=sentence,
            since=self._since,
            title=self._title_chosen or self._title_made,
            model=self._model,
            compactions=self._compactions,
            last_turn=self._last_turn,
            context=self._context,
            loop=self._attempts.loop,
            said=self._said,
            tidied=self._tidied,
            commands=tuple(self._commands.values()),
        )

    def _shown(self) -> tuple[bool, str | Sentence | None, Activity, str | Sentence]:
        calls = tuple(self._open.values())
        question = next((call.sentence for call in calls if call.tool == QUESTION), None)
        if calls:
            return True, question, calls[-1].activity, calls[-1].sentence
        working = self._running or self._helpers > 0
        return working, None, Activity.THINKING if working else Activity.NOTHING, ""

    def _add(self, entry: Entry) -> bool:
        match entry:
            case ToolStarted():
                return self._start(entry)
            case ToolFinished():
                return self._finish(entry)
            case MessageSent():
                new = entry.call not in self._sent
                self._sent.append(entry.call)
                return new
            case TurnEnded():
                return self._end_turn(entry)
            case Titled() | EffortSet() | Said() | Told():
                self._note(entry)
            case Compacted():
                self._compactions += 1
                self._full_at = entry.tokens or self._full_at
                self._context = None
            case Spent():
                self._measure(entry)
            case Answered():
                self._drop_abandoned(entry.answer)
                self._begin_turn()
            case _:  # Jemand hat geschrieben, oder die Sitzung ist von selbst aufgewacht.
                self._said = None
                self._begin_turn()
        return True

    def _note(self, entry: Titled | EffortSet | Said | Told) -> None:
        """Was am Zug nichts ändert. Hooks reden auch noch, wenn der Nutzer ihn eben abbrach."""
        if isinstance(entry, Titled):
            self._name(entry)
        elif isinstance(entry, EffortSet):
            self._effort = entry.effort
        elif isinstance(entry, Said):
            self._said = entry.at

    def _measure(self, spent: Spent) -> None:
        """Ein Helfer hat seinen eigenen Kontext und oft ein anderes Modell, und der Zug weiß auch
        ohne ihn Bescheid."""
        tokens = spent.tokens
        if spent.helper is not None:
            return
        if spent.model:
            self._model = UsedModel(spent.model, self._effort, spent.at)
        if not tokens.prompt:
            return
        if tokens.cache_write:
            self._warm_for = timedelta(hours=1) if tokens.cache_write_1h else timedelta(minutes=5)
        warm_until = spent.at + self._warm_for if self._warm_for else None
        self._context = Context(tokens.prompt, self._full_at, warm_until)

    def _start(self, call: ToolStarted) -> bool:
        if call.helper is None:
            self._begin_turn()
        new = call.call not in self._known
        if new:
            self._known.append(call.call)
        if new:
            self._open[call.call] = call
        elif first := self._open.get(call.call):  # Jede der beiden Zeilen weiß etwas anderes.
            self._open[call.call] = replace(
                first, helper=first.helper or call.helper, answer=first.answer or call.answer
            )
        return new

    def _finish(self, result: ToolFinished) -> bool:
        started = self._open.pop(result.call, None)
        if started and started.helper is None:
            self._attempts.add(started.tool, result)
        if started and started.tidies and not (result.failed or result.cancelled):
            self._tidied = result.at
        if started and started.helper is None and result.task:
            self._commands[result.task] = Command(result.at, started.sentence)
        # Beim Einstieg mitten im Protokoll kennen wir den Anfang des Aufrufs nicht.
        unknown = result.call not in self._known
        if unknown:
            self._known.append(result.call)
        return started is not None or unknown

    def _end_commands(self, entry: Entry) -> None:
        over = entry.over if isinstance(entry, ToolFinished) else ()
        if isinstance(entry, Told | Woken):
            over = over_in(entry.text)
        for task in over:
            self._commands.pop(task, None)

    def _drop_abandoned(self, answer: str) -> None:
        """Eine neue Antwort gibt es erst, wenn jeder frühere Aufruf ein Ergebnis hat.

        Fehlt es im Protokoll, wurde die Sitzung beendet und später fortgesetzt. Sonst stünde hier
        für immer „wartet auf dich“.
        """
        for call in tuple(self._open.values()):
            if call.helper is None and call.answer not in (None, answer):
                del self._open[call.call]

    def _begin_turn(self) -> None:
        self._running = True
        self._last_turn = None

    def _end_turn(self, turn: TurnEnded) -> bool:
        self._helpers = turn.helpers
        self._open = {
            key: call
            for key, call in self._open.items()
            if call.helper is not None and turn.helpers > 0
        }
        self._attempts.start_over()
        if turn.ending is not Ending.DONE:
            self._said = None
        # Nach einer Fehlermeldung folgt oft noch das gewöhnliche Zugende. Die Ursache bleibt.
        new = self._running
        self._running = False
        if new or self._last_turn is None or self._last_turn.ending is Ending.DONE:
            self._last_turn = turn
        return new

    def _name(self, entry: Titled) -> None:
        if entry.chosen:
            self._title_chosen = entry.title
        else:
            self._title_made = entry.title
