"""Was auf dem Tisch einer Rolle steht (docs/spec.md, Abschnitt 2)."""

from collections.abc import Mapping
from enum import StrEnum

from officorama.shared.language import Language
from officorama.shared.roles import Part, part_of


class Outfit(StrEnum):
    """Die Werte stehen so in der Schnittstelle und in `einstellungen.json`."""

    LEAD = "leitung"
    GAME = "spiel"
    ART = "grafik"
    INDUSTRY = "industrie"
    PERFORMANCE = "performance"
    TESTER = "tester"
    PROGRAMMING = "programmierung"
    DESIGN = "gestaltung"
    TEXTS = "texte"
    RESEARCH = "recherche"
    SOUND = "ton"
    CLEANING = "reinigung"
    """Wer sie hat, geht bei der Arbeit mit Wischmopp und Eimer durch den Raum."""


_USUAL: Mapping[Part, Outfit | None] = {
    Part.LEAD: Outfit.LEAD,
    Part.GAME: Outfit.GAME,
    Part.ART: Outfit.ART,
    Part.INDUSTRY: Outfit.INDUSTRY,
    Part.PERFORMANCE: Outfit.PERFORMANCE,
    Part.TESTER: Outfit.TESTER,
    Part.PROGRAMMING: Outfit.PROGRAMMING,
    Part.DESIGN: Outfit.DESIGN,
    Part.TEST: Outfit.TESTER,
    Part.TEXTS: Outfit.TEXTS,
    Part.RESEARCH: Outfit.RESEARCH,
    Part.SOUND: Outfit.SOUND,
    Part.EXAMINER: None,
}
"""Diese Rollen kennt das Büro. Der Prüfer kommt nur zum Rückblick und lässt nichts stehen."""
USUAL: Mapping[str, Outfit | None] = {
    part.named(language): outfit for language in Language for part, outfit in _USUAL.items()
}


def outfit_of(role: str, chosen: Mapping[str, Outfit]) -> Outfit | None:
    """`chosen` gilt für eigene Rollen; `None` ist ein neutraler Tisch. Was der Nutzer einer Rolle
    gab, bevor das Büro ihren englischen Namen kannte, bleibt stehen."""
    part = part_of(role)
    if role in chosen and part and role != part.named(Language.GERMAN):
        return chosen[role]
    return USUAL[role] if role in USUAL else chosen.get(role)


def copied(chosen: Mapping[str, Outfit], role: str, name: str) -> Mapping[str, Outfit]:
    """`name` bekommt, was bei `role` steht: Auch umbenannt behält sie ihren Tisch, wie er ist."""
    outfit = None if name in USUAL else outfit_of(role, chosen)
    return {**without(chosen, name), **({name: outfit} if outfit else {})}


def without(chosen: Mapping[str, Outfit], role: str) -> Mapping[str, Outfit]:
    return {key: outfit for key, outfit in chosen.items() if key != role}
