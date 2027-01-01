"""Wie die Rollen heißen, die das Büro kennt, auf Deutsch und Englisch (ADR 0061).

Eine Rolle ist der Name, der in den Team-Dateien steht. Übersetzt wird er nie: Hier steht nur, wie
eine neue heißt, und welche zwei Namen dieselbe Aufgabe meinen.
"""

from collections.abc import Collection, Iterable
from enum import Enum

from officorama.shared.language import Language


class Part(Enum):
    """Die Aufgabe hinter dem Namen: deutsch, englisch."""

    LEAD = ("Leitung", "Lead")  # kein Text: je Sprache.
    GAME = ("Spiel", "Game")  # kein Text: Namen von Rollen, wie alle hier.
    ART = ("Grafik", "Graphics")  # kein Text: ebenso.
    INDUSTRY = ("Industrie", "Industry")  # kein Text: ebenso.
    PERFORMANCE = ("Performance", "Performance")
    TESTER = ("Tester", "Tester")
    EXAMINER = ("Prüfer", "Examiner")  # kein Text: ebenso.
    PROGRAMMING = ("Programmierung", "Programming")
    DESIGN = ("Gestaltung", "Design")
    TEST = ("Test", "Test")
    SOUND = ("Ton", "Sound")
    RESEARCH = ("Recherche", "Research")
    TEXTS = ("Texte", "Writing")
    IDEAS = ("Ideen", "Ideas")  # kein Text: ebenso.
    REVIEW = ("Durchsicht", "Review")  # kein Text: ebenso.
    GUIDE = ("Auskunft", "Guide")  # kein Text: ebenso.

    def named(self, language: Language) -> str:
        german, english = self.value
        return german if language is Language.GERMAN else english


_PARTS = {name.casefold(): part for part in Part for name in part.value}


LEAD = Part.LEAD.named(Language.GERMAN)
EXAMINER = Part.EXAMINER.named(Language.GERMAN)


def part_of(role: str | None) -> Part | None:
    """`None` bei einer eigenen Rolle des Projekts."""
    return _PARTS.get((role or "").casefold())


def is_lead(role: str | None) -> bool:
    return part_of(role) is Part.LEAD


def is_examiner(role: str | None) -> bool:
    return part_of(role) is Part.EXAMINER


def as_here(role: str, here: Collection[str]) -> str | None:
    """Wie diese Rolle in einem Büro heißt, das die Rollen `here` hat: „Lead“ ist dort die Leitung,
    wo es nur die gibt. `None`, wenn sie dort niemand hat."""
    same = next((each for each in here if each.casefold() == role.casefold()), None)
    part = part_of(role)
    return same or next((each for each in here if part and part_of(each) is part), None)


def lead_of(roles: Iterable[str | None]) -> str:
    """Wie die Leitung hier heißt. Gibt es keine, heißt sie wie im ersten Projekt."""
    return next((role for role in roles if role and is_lead(role)), LEAD)
