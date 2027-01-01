"""Den Kontext einer Sitzung leeren oder sie beenden: worum das Büro bittet und was daraus wurde
(docs/adr/0042-frisch-weitermachen.md, 0049-feierabend.md)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Outcome(StrEnum):
    """Die deutschen Werte schreibt das Startskript (`clearing.py`)."""

    DONE = "fertig"
    LATE = "zu_spaet"
    OTHER = "andere_sitzung"
    BUSY = "arbeitet"
    HELD = "hold"
    ASKING = "rueckfrage"
    POST = "post"
    DIALOG = "dialog"
    TEXT = "text"
    NOTHING = "ohne_wirkung"


@dataclass(frozen=True, slots=True)
class Clearing:
    """Die Bitte. Einen Text zum Tippen nennt sie nicht: Getippt wird immer nur `/clear`, oder
    `/exit`, wenn die Sitzung gehen soll."""

    id: str
    session: str
    """Nur dieses Gespräch. Läuft dort inzwischen ein anderes, geschieht nichts."""
    looked: datetime
    """Was danach noch geschah, wusste das Büro nicht. Dann geschieht auch nichts."""
    afterwards: str | None = None
    """Diese Nachricht weckt sie im neuen Gespräch. Gelingt das Leeren nicht, bekommt sie
    niemand."""


@dataclass(frozen=True, slots=True)
class Cleared:
    id: str
    """Die der Bitte."""
    outcome: Outcome
