"""Ein Rechner mit Fenstern, auf dem Sitzungen nur zum Schein starten."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace

from officorama.steuerung.domain.background import Launched
from officorama.steuerung.domain.launch import NoClaudeError, NoTerminalError
from officorama.steuerung.ports.terminals import Background, Orders, Terminals


class FakeTerminals(Terminals):
    def __init__(self) -> None:
        self.program: str | None = "claude.exe"
        self.opened: list[Sequence[str]] = []
        self.hidden: list[Sequence[str]] = []
        """Was unsichtbar startete."""
        self.consoles: dict[int, bool] = {}
        """Je Fenster einer Konsole, ob es zu sehen ist."""
        self.consoles_opened: list[Sequence[str]] = []
        """Was in einer gewöhnlichen Konsole startete."""
        self.has_windows_terminal = True
        self.fails: Exception | None = None
        self.places: dict[int, int] = {}
        """Je Prozess sein Fenster."""
        self.front: int | None = None

    def claude(self) -> str:
        if self.program is None:
            raise NoClaudeError
        return self.program

    def open(self, arguments: Sequence[str]) -> None:
        if self.fails:
            raise self.fails
        if not self.has_windows_terminal:
            raise NoTerminalError
        self.opened.append(arguments)

    def open_console(self, command: Sequence[str]) -> None:
        self.consoles_opened.append(command)

    def open_hidden(self, command: Sequence[str]) -> None:
        if self.fails:
            raise self.fails
        self.hidden.append(command)

    def is_visible(self, window: int) -> bool | None:
        return self.consoles.get(window)

    def set_visible(self, window: int, visible: bool) -> None:
        assert window in self.consoles, "ein fremdes Fenster"
        self.consoles[window] = visible

    def windows(self, processes: Collection[int]) -> Mapping[int, int]:
        return {pid: window for pid, window in self.places.items() if pid in processes}

    def bring_to_front(self, window: int) -> None:
        self.front = window


class FakeOrders(Orders):
    def __init__(self) -> None:
        self.written: list[tuple[str, str, Sequence[str], str, str | None]] = []
        self.background: dict[str, Launched] = {}
        """Je Briefkasten, was im Hintergrund startete."""
        self.farewells: list[str] = []
        self.locked: set[str] = set()
        """In deren Fenster läuft schon das Skript."""
        self.opened: set[str] = set()
        """Neu begonnen in einem gewöhnlichen Fenster, das noch offen ist."""
        self.fails: Exception | None = None

    def write(
        self,
        mailbox: str,
        program: str,
        arguments: Sequence[str],
        folder: str,
        resume: str | None,
        background: Background | None = None,
        fresh: str | None = None,
    ) -> list[str]:
        if background:
            self.background[mailbox] = Launched(mailbox, background.session, background.begun)
            self.farewells.append(background.farewell)
        if self.fails:
            raise self.fails
        self.written.append((mailbox, program, arguments, folder, resume))
        if fresh:
            self.opened.add(fresh)
        return ["starte", mailbox]

    def is_open(self, session: str) -> bool:
        return session in self.opened

    def is_running(self, session: str) -> bool:
        return session in self.locked

    def launched(self) -> tuple[Launched, ...]:
        return tuple(self.background.values())

    def forget(self, mailbox: str) -> None:
        self.background.pop(mailbox, None)

    def reports(self, mailbox: str, **facts: object) -> None:
        """Was sonst das Startskript und Windows sagen."""
        self.background[mailbox] = replace(self.background[mailbox], **facts)  # pyright: ignore[reportArgumentType]
