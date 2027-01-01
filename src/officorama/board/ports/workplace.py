"""Was eine Sitzung beim Abgeben aus der Hand gibt."""

from datetime import datetime
from typing import Protocol

from officorama.board.domain.evidence import Seen
from officorama.board.domain.handing_in import HandedIn


class Workplace(Protocol):
    def seen(self, since: datetime | None, first: datetime | None, before: HandedIn | None) -> Seen:
        """Woran sie seit `since` gearbeitet hat und was davon noch offen ist. `handed` ist darin
        `None`, wenn dabei kein Commit entstand oder der Ordner kein Git hat.

        `since` ist `None`, wenn niemand weiß, wann sie begann. `first`: wann jemand die Karte zum
        ersten Mal nahm; ab da zählen ihre Commits. `before`: was von ihr schon abgegeben war. Dann
        zählt auch, dass sie nur den Hauptbranch hereinholte. Wirft nie."""
        ...
