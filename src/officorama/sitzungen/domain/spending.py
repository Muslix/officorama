"""Ein Stück eines Protokolls, gelesen nur auf das, was Antworten verbraucht haben."""

from collections.abc import Sequence
from dataclasses import dataclass

from officorama.sitzungen.domain.events import Entry


@dataclass(frozen=True, slots=True)
class Bite:
    rows: Sequence[Sequence[Entry]]
    bookmark: str
    """Damit geht es beim nächsten Mal hinter diesem Stück weiter, auch nach einem Neustart."""
    length: int
    """So viele Bytes waren es."""
    more: bool
    """Dahinter steht schon das nächste."""
    beginning: bool = False
    """Davor steht nichts mehr."""
