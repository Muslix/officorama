"""Welche Rollen ein Büro hat, wie sie in seinen Einstellungen stehen (docs/spec.md, Abschnitt 4).

Verbindlich ist seine Datenbank (docs/adr/0074-rollen-am-board.md). Hier steht eine Kopie davon,
für den Fall, dass die Datenbank verloren geht, und für den Umzug auf einen anderen PC.
"""

from dataclasses import dataclass

from officorama.shared.language import Language
from officorama.team.domain.team import Job


@dataclass(frozen=True, slots=True)
class Added:
    """Von früher: dazugenommen, als die Rollen noch in `ABLAUF.md` standen. Wird übernommen."""

    role: str
    does: str


@dataclass(frozen=True, slots=True)
class Change:
    """Daran erkennt das Büro, wie jemand mit dem alten Namen heute heißt. Solange `adopted` fehlt,
    ist es vielleicht noch ein Wunsch von früher, der so nie in `ABLAUF.md` ankam."""

    role: str
    """Wie sie früher hieß."""
    name: str
    """Wie sie danach hieß; derselbe Name, wenn sich nur die Aufgabe ändern sollte."""
    does: str
    before: str = ""
    """Was vorher als Aufgabe dastand. Steht dort etwas anderes, hat jemand die Datei geändert."""


@dataclass(frozen=True, slots=True)
class OfficeRoles:
    own: tuple[Job, ...] = ()
    """Die ganze Liste; leer: die, die „Team einrichten“ vorschlägt."""
    added: tuple[Added, ...] = ()
    changed: tuple[Change, ...] = ()
    hidden: tuple[str, ...] = ()
    adopted: bool = False
    """Ob `own` aus der Datenbank kommt. Dann zählt die Tabelle in `ABLAUF.md` nicht mehr."""
    language: Language = Language.GERMAN
    """In ihr heißen die vorgeschlagenen. Sie steht seit dem Eröffnen fest: Schreibt das Büro
    später in einer anderen, heißt trotzdem niemand plötzlich anders (ADR 0061)."""
