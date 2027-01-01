"""Die Arbeitsregeln, mit denen ein neues Team anfängt (docs/spec.md, 10).

Wenige, und nur, was das Büro nicht selbst regelt: Was am Board gilt, sagen Einstieg und Werkzeuge.
Es gibt sie auf Deutsch und Englisch, in der Sprache des Büros (ADR 0061).
"""

from collections.abc import Iterable
from dataclasses import dataclass

from officorama.shared.language import Language
from officorama.shared.roles import Part, part_of


@dataclass(frozen=True, slots=True)
class Starter:
    text: str
    roles: tuple[str, ...] = ()
    """Für wen; leer: für alle."""


@dataclass(frozen=True, slots=True)
class _Words:
    done: str
    tested: str
    """Mit `role`, wie die Rolle fürs Testen heißt."""
    not_self: str
    alone: str
    folder: str
    shared: str
    postponed: str
    measured: str


def starters(roles: Iterable[str], language: Language) -> tuple[Starter, ...]:
    """Was zu diesen Rollen passt. Die allgemeinen zuerst."""
    crew = tuple(roles)
    words = _WORDS[language]
    here = {part: role for role in crew if (part := part_of(role))}
    tester = here.get(Part.TEST) or here.get(Part.TESTER)
    if tester:
        checked = words.tested.format(role=tester)
    else:
        checked = words.not_self if len(crew) > 1 else words.alone
    found = [Starter(words.done), Starter(checked)]
    if len(crew) > 1:
        found += [Starter(words.folder), Starter(words.shared)]
    if lead := here.get(Part.LEAD):
        found.append(Starter(words.postponed, (lead,)))
    if examiner := here.get(Part.EXAMINER):
        found.append(Starter(words.measured, (examiner,)))
    return tuple(found)


_WORDS = {
    Language.GERMAN: _Words(
        "Eine Karte geht erst zum Prüfen, "  # kein Text: Vorlage, je Sprache.
        "wenn stimmt, was unter „Fertig, wenn …“ steht.",  # kein Text: ebenso.
        "Fertige Karten prüft die Rolle {role}, nie wer sie gebaut hat.",  # kein Text: ebenso.
        "Fertige Karten prüft eine andere Rolle, nie wer sie gebaut hat.",  # kein Text: ebenso.
        "Das Urteil über fertige Karten hat der Nutzer.",  # kein Text: ebenso.
        "Unter `docs` ändert jede Rolle nur den Ordner, der heißt wie sie.",  # kein Text: ebenso.
        "Was auch bei anderen Karten hilft, "  # kein Text: ebenso.
        "kommt ans schwarze Brett, mit Beleg: Datei, Commit oder Messung.",  # kein Text: ebenso.
        "Zurückgestellt wird nur, "  # kein Text: ebenso.
        "was wirklich später kommen soll, mit einem Grund.",  # kein Text: ebenso.
        "„Vorher“ und „Nachher“ misst du auf dieselbe Weise: "  # kein Text: ebenso.
        "Zahlen, keine Eindrücke. Umgebaut wird dabei nichts.",  # kein Text: ebenso.
    ),
    Language.ENGLISH: _Words(
        "A card goes to checking only once what it says under “Done when …” is true.",
        "The role {role} checks finished cards, never whoever built them.",
        "Another role checks finished cards, never whoever built them.",
        "The user has the verdict on finished cards.",
        "Under `docs`, every role changes only the folder named after it.",
        "What also helps with other cards goes on the notice board, "
        "with evidence: a file, a commit or a measurement.",
        "Only what should really come later is put off, with a reason.",
        "Measure “before” and “after” in the same way: numbers, not impressions. "
        "Rebuild nothing while doing so.",
    ),
}
