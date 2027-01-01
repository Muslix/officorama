"""Was das Programm über sich selbst weiß: seine Fehler, seinen Verbrauch, den letzten Absturz."""

import logging
from dataclasses import dataclass, field

from officorama.diagnose.application.notebook import Notebook
from officorama.diagnose.domain.trouble import Crash, Trouble, fault_in_page
from officorama.diagnose.domain.use import OwnUse
from officorama.diagnose.ports.machine import OwnProcess
from officorama.shared.language import sentence

logger = logging.getLogger(__name__)

_LONGEST_MESSAGE = 200
IN_PAGE = sentence("trouble.page")


@dataclass(frozen=True, slots=True)
class Diagnostics:
    notebook: Notebook
    process: OwnProcess
    system: str
    """Windows und Python, je mit Version."""
    user: str
    """So heißt der Nutzer am PC. Im Bericht darf das nicht stehen."""
    crash: Crash | None = None
    logs: bool = field(default=True)
    """Falsch in der Vorführung: Sie hat kein Protokoll, das ins Heft führt."""

    def troubles(self) -> tuple[Trouble, ...]:
        return self.notebook.troubles()

    def use(self) -> OwnUse:
        return self.process.use()

    def page_failed(self, kind: str, message: str, stack: str) -> None:
        """Ein Fehler in der Seite steht danach auch in `programm.log`."""
        fault = fault_in_page(kind, stack)
        if not self.logs:
            self.notebook.note(IN_PAGE, fault)
            return
        short = " ".join(message.split())[:_LONGEST_MESSAGE]
        about = {"said": IN_PAGE, "fault": fault}
        logger.error("In der Seite: %s: %s %s", fault.kind, short, fault.places, extra=about)
