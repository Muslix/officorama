from datetime import datetime
from typing import Protocol

from officorama.diagnose.domain.trouble import Crash, Fault


class RunMemory(Protocol):
    """Merkt sich über das Ende des Programms hinaus, dass es lief."""

    def begin(self, now: datetime) -> Crash | None:
        """Ab jetzt läuft es. Liefert, wie es das vorige Mal ausging, wenn es nicht gut war."""
        ...

    def crashed(self, now: datetime, fault: Fault) -> None: ...

    def end(self) -> None:
        """Es endet von selbst, alles ist gut."""
        ...
