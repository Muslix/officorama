"""Ein nachgemachter Schreibtisch, der sich merkt, was auf ihm geschah."""

from collections.abc import Collection
from pathlib import Path

EDGE = Path("C:/Programme/Edge/msedge.exe")
BRAVE = Path("C:/Programme/Brave/brave.exe")
CHROME = Path("C:/Programme/Chrome/chrome.exe")


class FakeDesktop:
    def __init__(
        self,
        default: str = "MSEdgeHTM",
        installed: Collection[Path] = (EDGE,),
        broken: Collection[Path] = (),
        open_window: bool = False,
    ) -> None:
        self.done: list[tuple[object, ...]] = []
        self.complaints: list[str] = []
        self._default = default
        self._installed = installed
        self._broken = broken
        self._open_window = open_window

    def default_browser(self) -> str:
        return self._default

    def find(self, program: str) -> Path | None:
        return next((path for path in self._installed if path.name == program), None)

    def run(self, program: Path, argument: str) -> None:
        if program in self._broken:
            raise OSError
        self.done.append(("run", program, argument))

    def open_tab(self, address: str) -> None:
        self.done.append(("tab", address))

    def bring_to_front(self) -> bool:
        self.done.append(("front",))
        return self._open_window

    def complain(self, text: str) -> None:
        self.complaints.append(text)
