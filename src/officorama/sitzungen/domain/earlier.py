"""Eine Sitzung, deren Protokoll noch da ist: Ist sie beendet, lässt sie sich fortsetzen."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class EarlierSession:
    id: str
    folder: str
    """Dort lief sie zuletzt. Nur in diesem Ordner findet Claude Code sie wieder."""
    last: datetime
    """In Ortszeit, so steht es in der Auswahl."""
    name: str = ""
    """Vom Nutzer oder vom Büro gegeben."""
    title: str = ""
    """Von Claude Code ausgedacht."""
    opening: tuple[str, ...] = ()
    """Die ersten Nachrichten des Nutzers."""
    model: str = ""
    """Kennung des Modells, das zuletzt antwortete; leer, wenn unbekannt."""
