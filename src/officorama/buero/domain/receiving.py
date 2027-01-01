"""Wer nie eine Karte bekommt (docs/adr/0064-wer-prueft-und-wer-zurueckholt.md)."""

import re
from collections.abc import Iterable

from officorama.board.domain.actors import Meant
from officorama.buero.domain.readings import Person
from officorama.shared.roles import is_examiner

_PROJECT = re.compile(r"\s*\([^()]*\)\s*$")
"""Das Büro nennt Sitzungen „<Rolle> (<Projekt>)“."""


def only_examiner(meant: Meant, people: Iterable[Person]) -> bool:
    """Ob die Karte nur der Prüfer bekäme. Bei einer Person zählt ihre Rolle, denn heißen kann sie,
    wie sie will. Ihr Name zählt nur, wenn das Büro keine Rolle von ihr kennt."""
    if meant.person is None:
        return meant.examines
    role = next((each.role for each in people if each.id == meant.person), None)
    return is_examiner(role or _PROJECT.sub("", meant.name))
