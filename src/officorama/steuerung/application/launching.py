"""Startet Sitzungen, setzt beendete fort und holt ihr Fenster nach vorn."""

from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock

from officorama.shared.language import Language
from officorama.sitzungen.application.running import Running
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.launch import (
    NetworkFolderError,
    NoTerminalError,
    NoWindowError,
    StillRunningError,
    UnclearSessionsError,
    WindowOpenError,
    claude_arguments,
    lands_elsewhere,
    terminal_arguments,
)
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.ports.terminals import Background, Orders, Terminals

OPENING = timedelta(seconds=30)
"""So lange braucht ein neues Fenster höchstens, bis darin das Schloss der Sitzung gilt."""


class Launcher:
    """Aus jedem Thread."""

    def __init__(
        self,
        steering: Steering,
        terminals: Terminals,
        orders: Orders,
        running: Callable[[], Running],
        now: Callable[[], datetime],
    ) -> None:
        self._steering = steering
        self._terminals = terminals
        self._orders = orders
        self._running = running
        self._now = now
        self._starting = Lock()
        self._resumed: dict[str, tuple[datetime, str | None]] = {}
        """Je Gespräch, wann wir es zuletzt fortsetzten, und im Hintergrund sein Briefkasten."""

    def running(self) -> Collection[str]:
        """Kennungen aller Sitzungen, die gerade laufen, auch der von Hand gestarteten.

        Wirft `UnclearSessionsError`, wenn vielleicht eine fehlt.
        """
        running = self._running()
        if not running.complete:
            raise UnclearSessionsError
        return {session.id for session in running.sessions}

    def start(
        self,
        folder: str,
        model: ModelChoice,
        name: str | None = None,
        resume: str | None = None,
        session: str | None = None,
        board: Path | None = None,
        letters: Sequence[str] = (),
        task: str | None = None,
        slim: Mapping[str, object] | None = None,
        farewell: str | None = None,
        entry: Sequence[str] = (),
        language: Language = Language.GERMAN,
    ) -> None:
        """Ohne `name` heißt sie, wie sie heißt. `session` und `board` wie bei `claude_arguments`.
        `letters` liegen schon in ihrem Briefkasten, wenn sie kommt, mit `task`
        hat sie gleich etwas zu tun. `slim` sagt, was sie nicht lädt (`slim_settings`).

        `entry` gibt aus, was sie zum Anfangen wissen muss, bei jedem Beginn eines Gesprächs.
        `language`: in ihr schreibt das Büro ihr.

        Mit `farewell` läuft sie im Hintergrund. Das steht nach einem Fehler in ihrem Fenster.

        Wirft `StillRunningError`, `WindowOpenError`, `UnclearSessionsError`, `NoClaudeError`,
        `NetworkFolderError` oder `OSError`; dann ist nichts gestartet."""
        with self._starting:
            if resume:
                self._refuse_twice(resume)
            program = self._terminals.claude()
            if lands_elsewhere(program, folder):
                raise NetworkFolderError
            start = self._steering.prepare(slim or {}, entry, language)
            arguments = claude_arguments(
                start.settings, start.introduction, model, name, resume, session, board, task
            )
            background = farewell and Background(
                resume or session or "", self._now(), name, farewell
            )
            try:
                for letter in letters:
                    self._steering.write(start.mailbox, letter)
                command = self._orders.write(
                    start.mailbox,
                    program,
                    arguments,
                    folder,
                    resume,
                    background or None,
                    fresh=None if background else session,
                )
                if background:
                    self._terminals.open_hidden(command)
                else:
                    self._open(folder, name, command)
            except Exception:
                self._orders.forget(start.mailbox)
                self._steering.discard(start.mailbox)
                raise
            if resume:
                self._resumed[resume] = self._now(), start.mailbox if background else None

    def is_open(self, session: str) -> bool:
        """Siehe `Orders.is_open`."""
        return self._orders.is_open(session)

    def show(self, session: str) -> bool:
        """Holt ihr Fenster nach vorn. `True`, wenn darin noch eine andere Sitzung läuft.

        Wirft `NoWindowError`.
        """
        running = self._running().sessions
        here = [each for each in running if each.id == session]
        windows = self._terminals.windows({each.pid for each in running})
        # In zwei Terminals offen: Es zählt, wo zuletzt etwas geschah.
        here.sort(key=lambda each: each.updated_ms, reverse=True)
        window = next((windows[each.pid] for each in here if each.pid in windows), None)
        if window is None:
            raise NoWindowError
        self._terminals.bring_to_front(window)
        return sum(other == window for other in windows.values()) > 1

    def _open(self, folder: str, name: str | None, command: Sequence[str]) -> None:
        try:
            self._terminals.open(terminal_arguments(folder, name, command))
        except NoTerminalError:
            # Windows 10 bringt es nicht mit. Eine Konsole hat jeder PC.
            self._terminals.open_console(command)

    def _refuse_twice(self, session: str) -> None:
        """Setzte man eine laufende fort, schrieben zwei Prozesse in dasselbe Protokoll."""
        running = self._running()
        if self._is_opening(session) or any(each.id == session for each in running.sessions):
            raise StillRunningError
        if self._orders.is_running(session):
            raise WindowOpenError
        if not running.complete:
            raise UnclearSessionsError

    def _is_opening(self, session: str) -> bool:
        started, mailbox = self._resumed.get(session, (None, None))
        if started is None or self._now() - started >= OPENING:
            return False
        # Im Hintergrund wissen wir es genauer: Scheiterte der Start, darf es gleich noch einmal.
        return mailbox is None or any(
            each.id == mailbox and not each.failed for each in self._orders.launched()
        )
