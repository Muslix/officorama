from collections.abc import Mapping
from datetime import datetime
from typing import Protocol

from officorama.shared.language import Sentence
from officorama.sitzungen.domain.session import Session


class SessionRegistry(Protocol):
    def sessions(self) -> list[Session]:
        """Auch beendete: Ihre Einträge bleiben oft liegen."""
        ...

    def hint(self) -> Sentence | None:
        """Was beim letzten Lesen fehlte, als Satzteil für `quellen` im Stand."""
        ...

    def unclear(self) -> Mapping[int, datetime | None]:
        """Zu welchen Prozessen der Eintrag beim letzten Lesen nicht zu verstehen war, und wann er
        zuletzt geschrieben wurde. `None`, wenn das nicht zu erfahren ist."""
        ...
