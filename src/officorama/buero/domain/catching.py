"""Was ein Büro sagt, wenn der Hauptbranch weiter ist: das Einstellbare (docs/adr/0066)."""

from dataclasses import dataclass

AFTER = 30
MOST_AFTER = 1000


@dataclass(frozen=True, slots=True)
class OfficeCatching:
    hints: bool = True
    """Ob es den Betroffenen still sagt, was im Hauptbranch neu ist."""
    after: int = AFTER
    """Fehlen einem Branch mehr Commits, kommt vor der nächsten Karte das Aufholen."""
