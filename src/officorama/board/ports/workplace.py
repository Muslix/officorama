"""Was eine Sitzung beim Abgeben aus der Hand gibt."""

from datetime import datetime
from typing import Protocol

from officorama.board.domain.handing_in import HandedIn


class Workplace(Protocol):
    def handed_in(self, since: datetime, *, again: bool) -> HandedIn | None:
        """Der Stand, an dem sie seit `since` gearbeitet hat; `None`, wenn dabei kein Commit
        entstand oder der Ordner kein Git hat. `again`: Von der Karte gibt es schon einen. Dann
        zählt auch, dass sie nur den Hauptbranch hereinholte. Wirft nie: Antwortet Git nicht, ist
        es `UNANSWERED`."""
        ...
