"""Mit welchem Modell und Aufwand eine Sitzung startet (docs/spec.md, Abschnitt 4 und 8).

Beides wird Teil des Befehls. Darum gibt es keine `ModelChoice`, in der etwas anderes steht als ein
Name aus der Liste oder eine Kennung, die Zeichen für Zeichen wie eine aussieht.
"""

import re
from dataclasses import dataclass

MODELS = ("opus", "sonnet", "haiku", "fable")
"""Damit meint Claude Code immer die neueste Version."""
EFFORTS = ("low", "medium", "high", "xhigh", "max")
LONGEST_MODEL = 60
_EXACT = re.compile(r"claude(?:-[a-z0-9]+)+(?:\[1m\])?")
"""`[1m]` steht für den großen Kontext. Ob es das Modell gibt, weiß erst Claude Code."""


class UnknownModelError(Exception):
    """Weder ein Name aus der Liste noch eine Kennung."""


class UnknownEffortError(Exception):
    """Diese Stufe gibt es nicht."""


@dataclass(frozen=True, slots=True)
class ModelChoice:
    """Wirft `UnknownModelError` oder `UnknownEffortError`."""

    model: str
    effort: str

    def __post_init__(self) -> None:
        exact = len(self.model) <= LONGEST_MODEL and _EXACT.fullmatch(self.model)
        if self.model not in MODELS and not exact:
            raise UnknownModelError
        if self.effort not in EFFORTS:
            raise UnknownEffortError


PRESET = ModelChoice("opus", "xhigh")
"""Gilt überall, wo der Nutzer nichts gewählt hat."""
