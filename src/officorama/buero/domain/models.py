"""Welches Modell mit welchem Aufwand der Nutzer in einem Büro wem gibt (docs/spec.md, 4)."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from officorama.sitzungen.domain.journal import UsedModel
from officorama.steuerung.domain.models import (
    PRESET,
    ModelChoice,
    UnknownEffortError,
    UnknownModelError,
)


@dataclass(frozen=True, slots=True)
class OfficeModels:
    everyone: ModelChoice = PRESET
    """Für jede Rolle ohne eigene Wahl und für alle ohne Rolle."""
    roles: Mapping[str, ModelChoice] = field(default_factory=dict[str, ModelChoice])

    def of(self, role: str | None) -> ModelChoice:
        return self.roles.get(role or "", self.everyone)

    def chosen(self, role: str | None, choice: ModelChoice) -> OfficeModels:
        """Ohne Rolle gilt die Wahl für alle im Büro, auch für die mit einer eigenen."""
        if role is None:
            return OfficeModels(choice)
        others = {key: value for key, value in self.roles.items() if key != role}
        return replace(self, roles=others if choice == self.everyone else others | {role: choice})

    def copied(self, role: str, name: str) -> OfficeModels:
        """`name` bekommt, was für `role` gewählt ist. Die Wahl hängt an der Rolle, auch wenn sie
        umbenannt wird."""
        return self.chosen(name, self.of(role))

    def without(self, role: str) -> OfficeModels:
        return self.chosen(role, self.everyone)


def as_it_runs(used: UsedModel | None, chosen: ModelChoice) -> ModelChoice:
    """Wie `starts_like`; ohne Angabe im Protokoll gilt `chosen`."""
    return starts_like(used.name, used.effort, chosen) if used else chosen


def starts_like(name: str, effort: str | None, chosen: ModelChoice) -> ModelChoice:
    """Womit eine Sitzung laut Protokoll läuft, so dass eine neue genauso startet.

    Meint `chosen` dasselbe Modell, bleibt es bei diesem Namen: Das Protokoll verschweigt `[1m]`.
    Läuft etwas, womit das Büro niemanden startet, gilt `chosen`.
    """
    same = chosen.model.removesuffix("[1m]") == name or chosen.model in name.split("-")
    try:
        return ModelChoice(chosen.model if same else name, effort or chosen.effort)
    except UnknownModelError, UnknownEffortError:
        return chosen
