from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class OwnUse:
    """Was das Büro selbst braucht."""

    cpu: float
    """Prozent des ganzen Rechners."""
    ram_mb: int
    since: datetime
    """Seit wann es läuft."""
