from collections.abc import Sequence
from typing import Protocol

from officorama.buero.domain.events import Event
from officorama.buero.domain.state import State
from officorama.shared.language import Say


class Witness(Protocol):
    """Schreibt mit, was im Büro geschieht, auch wenn keine Seite offen ist.

    Läuft in einem eigenen Thread. Wirft `SourceError`, wenn etwas nicht zu speichern ist; dann
    steht das unter `quellen`, und das Büro läuft weiter.
    """

    interval: float
    """Sekunden zwischen zwei Blicken."""

    def see(self, state: State, events: Sequence[Event], say: Say) -> None:
        """`events` ist, was seit dem letzten Mal geschah, jedes Ereignis genau einmal."""
        ...

    def close(self) -> None:
        """Das Büro schließt. Kommt auch, während `see` noch läuft."""
        ...
