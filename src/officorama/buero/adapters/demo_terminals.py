"""Die Terminals im Hintergrund in der Vorführung. Was der Nutzer zeigt, gilt bis zum Ende des
Programms."""

from collections.abc import Callable, Iterable
from datetime import datetime

from officorama.buero.adapters.demo_settings import DemoSettings
from officorama.buero.domain.known_settings import TERMINALS
from officorama.buero.domain.readings import Person
from officorama.buero.ports.terminals import TerminalRoom
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.launch import NoWindowError


class DemoWindows:
    """Ein Terminal heißt hier wie seine Person."""

    def __init__(self, settings: DemoSettings) -> None:
        self._settings = settings
        self.shown: frozenset[str] = frozenset()
        self._ordinary: frozenset[str] = frozenset()
        """Wen der Nutzer mit einem gewöhnlichen Fenster startete."""
        self._unmarked: frozenset[tuple[str, str]] = frozenset()
        """Je Person die Markierungen, die er aufgehoben hat."""

    @property
    def in_background(self) -> bool:
        return self._settings.chosen(TERMINALS) in (None, TERMINALS.default)

    @in_background.setter
    def in_background(self, wanted: bool) -> None:
        self._settings.keep({TERMINALS: "im_hintergrund" if wanted else "mit_fenster"})

    def started(self, person: str) -> None:
        self.shown -= {person}
        self._ordinary -= {person}
        if not self.in_background:
            self._ordinary |= {person}

    def marked(self, person: str, since: float) -> str | None:
        """Die Markierung, die dort seit dieser Sekunde der Vorführung sein müsste."""
        marking = f"{since:.0f}"
        return None if (person, marking) in self._unmarked else marking

    def unmark(self, person: str, marking: str) -> None:
        self._unmarked |= {(person, marking)}

    def of(
        self,
        person: str,
        since: datetime,
        *,
        steerable: bool,
        silent: bool,
        marked: str | None = None,
    ) -> Terminal | None:
        """Von Hand gestartete haben keines, das dem Büro gehört."""
        if not silent and (not steerable or person in self._ordinary):
            return None
        return Terminal(
            person,
            person in self.shown,
            since,
            Trouble.SILENT if silent else None,
            clears=not silent,
            leaves=not silent,
            marked=marked,
        )


class DemoTerminals(TerminalRoom):
    def __init__(self, windows: DemoWindows, people: Callable[[], Iterable[Person]]) -> None:
        self._windows = windows
        self._people = people

    def in_background(self) -> bool:
        return self._windows.in_background

    def start_in_background(self, wanted: bool) -> None:
        self._windows.in_background = wanted

    def hidden(self) -> int:
        return len(self._open() - self._windows.shown)

    def show(self, terminal: str) -> None:
        self._windows.shown |= self._known(terminal)

    def hide(self, terminal: str) -> None:
        self._windows.shown -= self._known(terminal)

    def show_all(self) -> int:
        count = self.hidden()
        self._windows.shown |= self._open()
        return count

    def hide_all(self) -> int:
        count = len(self._open() & self._windows.shown)
        self._windows.shown -= self._open()
        return count

    def _open(self) -> frozenset[str]:
        return frozenset(each.terminal.id for each in self._people() if each.terminal)

    def _known(self, terminal: str) -> frozenset[str]:
        if terminal not in self._open():
            raise NoWindowError
        return frozenset({terminal})
