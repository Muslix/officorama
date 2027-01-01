"""Die Terminals im Hintergrund am echten PC, und ob neue dort beginnen."""

from officorama.buero.adapters.own_files import Settings
from officorama.buero.ports.terminals import TerminalRoom
from officorama.steuerung.application.backstage import Backstage


class OwnTerminals(TerminalRoom):
    def __init__(self, settings: Settings, backstage: Backstage) -> None:
        self._settings = settings
        self._backstage = backstage

    def in_background(self) -> bool:
        return self._settings.in_background()

    def start_in_background(self, wanted: bool) -> None:
        self._settings.keep_in_background(wanted)

    def hidden(self) -> int:
        return self._backstage.hidden()

    def show(self, terminal: str) -> None:
        self._backstage.show(terminal)

    def hide(self, terminal: str) -> None:
        self._backstage.hide(terminal)

    def show_all(self) -> int:
        return self._backstage.show_all()

    def hide_all(self) -> int:
        return self._backstage.hide_all()
