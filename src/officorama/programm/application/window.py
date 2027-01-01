"""Ein Doppelklick: Ist das Büro neu, öffnet es sein Fenster. Läuft es schon, kommt nur das."""

import logging
import time
from collections.abc import Callable

from officorama.programm.domain.window import in_order
from officorama.programm.ports.desktop import Desktop

logger = logging.getLogger(__name__)

PATIENCE = 10
"""So viele Pausen lang darf das andere Büro noch starten."""
PAUSE = 0.5


class Window:
    def __init__(
        self, desktop: Desktop, address: str, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        self._desktop = desktop
        self._address = address
        self._sleep = sleep

    def open(self) -> None:
        for browser in in_order(self._desktop.default_browser()):
            program = self._desktop.find(browser.program)
            if program is None:
                continue
            try:
                self._desktop.run(program, f"--app={self._address}")
            except OSError:
                logger.warning("%s ließ sich nicht starten", program, exc_info=True)
                continue
            logger.info("Fenster geöffnet mit %s", browser.program)
            return
        logger.warning("Weder Edge noch Brave noch Chrome da, also ein Reiter im Standard-Browser")
        self._desktop.open_tab(self._address)

    def back_again(self) -> None:
        """Nach einem Update steht das Fenster noch offen und lädt sich selbst neu."""
        if not self._desktop.bring_to_front():
            self.open()

    def visit(self, answers: Callable[[], bool]) -> bool:
        """Der Port ist vergeben. `False`, wenn dort kein Officorama antwortet."""
        if answers():
            logger.info("Läuft schon, nur das Fenster kommt")
            self.back_again()
            return True
        for _ in range(PATIENCE):
            self._sleep(PAUSE)
            if answers():
                # Zweimal schnell geklickt: Das andere öffnet sein Fenster gleich selbst.
                logger.info("Startet gerade schon")
                return True
        return False
