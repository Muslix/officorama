"""Platzhalter für Quellen, die es noch nicht gibt: Die Oberfläche sagt, dass sie fehlen."""

from typing import Never

from officorama.buero.adapters.claude_fit import NAME as CLAUDE_CODE
from officorama.buero.ports.sources import SourceError, Sources
from officorama.shared.language import Sentence, sentence

_MISSING = sentence("source.not_connected")


class NotConnected:
    interval = 3600.0

    def __init__(self, name: str, hint: Sentence = _MISSING) -> None:
        self.name = name
        self._hint = hint

    def read(self) -> Never:
        raise SourceError(self._hint)


def not_connected() -> Sources:
    return Sources(
        offices=NotConnected("Büros"),  # kein Text: So heißt die Quelle.
        people=NotConnected("Personen"),  # kein Text: So heißt die Quelle.
        usage=NotConnected("Last"),
        teams=NotConnected("Team"),
        boards=NotConnected("Board"),
        spending=NotConnected("Verbrauch"),  # kein Text: So heißt die Quelle.
        limits=NotConnected("Limit"),
        alerts=NotConnected("Warnungen"),
        checkouts=NotConnected("Git"),
        safety=NotConnected("Sicherung"),  # kein Text: So heißt die Quelle.
        fit=NotConnected(CLAUDE_CODE),
        helpers=NotConnected("Helfer"),
    )
