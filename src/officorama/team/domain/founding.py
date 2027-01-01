"""„Team einrichten“: welche Rollen möglich sind, was sie machen und wie ihre Ordner heißen
(docs/spec.md, 10)."""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from enum import StrEnum

from officorama.shared.language import Language, Sentence, sentence
from officorama.shared.roles import Part
from officorama.team.domain.markdown import says_nothing
from officorama.team.domain.team import Job


class Kind(StrEnum):
    """Was in einem Projekt entsteht."""

    GAME = "spiel"
    SOFTWARE = "programm"
    TEXTS = "texte"
    UNCLEAR = "unklar"


_SUGGESTED: Mapping[Kind, tuple[Part, ...]] = {
    Kind.GAME: (Part.LEAD, Part.GAME, Part.ART, Part.SOUND, Part.TEST, Part.EXAMINER),
    Kind.SOFTWARE: (Part.LEAD, Part.PROGRAMMING, Part.DESIGN, Part.TEST, Part.EXAMINER),
    Kind.TEXTS: (Part.LEAD, Part.RESEARCH, Part.TEXTS, Part.EXAMINER),
    Kind.UNCLEAR: (Part.LEAD, Part.PROGRAMMING, Part.TEST, Part.EXAMINER),
}
_FIRST_TWO: Mapping[Kind, tuple[Part, Part]] = {
    Kind.GAME: (Part.LEAD, Part.GAME),
    Kind.SOFTWARE: (Part.LEAD, Part.PROGRAMMING),
    Kind.TEXTS: (Part.LEAD, Part.TEXTS),
    Kind.UNCLEAR: (Part.LEAD, Part.PROGRAMMING),
}


def suggested(language: Language, *, sound: bool = True) -> Mapping[Kind, tuple[str, ...]]:
    """Je Art die Rollen. Die für Klänge gibt es nur, wo es Klänge gibt."""
    return {
        kind: tuple(part.named(language) for part in parts if sound or part is not Part.SOUND)
        for kind, parts in _SUGGESTED.items()
    }


def first_two(kind: Kind, language: Language) -> tuple[str, ...]:
    """„Zu zweit anfangen“: die Leitung und wer das macht, worum es geht."""
    return tuple(part.named(language) for part in _FIRST_TWO[kind])


_KNOWN = {role.casefold(): role for roles in suggested(Language.GERMAN).values() for role in roles}
"""Nur die deutschen: Eine eigene Rolle „design“ in einem deutschen Team heißt weiter so."""

MOST_ROLES = 12
LONGEST_ROLE = 40
"""Länger darf auch eine Rolle nicht sein, die der Nutzer in der Oberfläche vergibt."""
LONGEST_TASK = 200

_NAME = re.compile(r"[^\W_]+(?:[ -]+[^\W_]+)*")
"""Nur, was in `ABLAUF.md` nichts bedeutet und unter „Wer“ nicht zwei Rollen trennt. „Ton und Musik“
geht: Neben anderen, durch Komma getrennt, bleibt es dort eine Rolle."""
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})  # kein Text: für Ordnernamen.
_RESERVED = re.compile(r"team|con|prn|aux|nul|(?:com|lpt)\d")
"""`docs/team` gehört allen, und die anderen kann Windows nicht anlegen."""
_UNREADABLE = ("Cc", "Co", "Cs")
"""Steuerzeichen, privat vergebene und halbe Zeichen. Sie bedeuten nichts oder stören beim Lesen."""


class RolesRefusedError(Exception):
    """Mit diesen Rollen geht es nicht. `why` steht so in der Oberfläche."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


def roles_from(names: Iterable[str]) -> tuple[str, ...]:
    """Jede Rolle einmal; eine vorgeschlagene in ihrer Schreibweise."""
    roles: dict[str, str] = {}
    for name in names:
        role = unicodedata.normalize("NFC", " ".join(name.split()))
        if len(role) > LONGEST_ROLE:
            raise RolesRefusedError(sentence("founding.role_too_long", longest=LONGEST_ROLE))
        if not _NAME.fullmatch(role):
            raise RolesRefusedError(sentence("founding.role_letters"))
        roles.setdefault(role.casefold(), _KNOWN.get(role.casefold(), role))
    if not roles:
        raise RolesRefusedError(sentence("founding.no_role"))
    if len(roles) > MOST_ROLES:
        raise RolesRefusedError(sentence("founding.too_many", most=MOST_ROLES))
    return tuple(roles.values())


def task_from(role: str, text: str) -> str:
    """Was eine Rolle macht, in einer Zeile. Ohne das weiß eine Sitzung nicht, was sie tun soll."""
    letters = (" " if unicodedata.category(each) in _UNREADABLE else each for each in text)
    task = " ".join("".join(letters).split())
    if says_nothing(task):
        raise RolesRefusedError(sentence("founding.no_task", role=role))
    if len(task) > LONGEST_TASK:
        raise RolesRefusedError(sentence("founding.task_too_long", role=role, longest=LONGEST_TASK))
    return task


def crew_from(chosen: Iterable[Job]) -> tuple[Job, ...]:
    """Jede Rolle einmal, mit dem, was sie macht. Steht sie zweimal da, gilt der erste Satz."""
    tasks: dict[str, str] = {}
    for row in chosen:
        [role] = roles_from([row.role])
        tasks.setdefault(role, row.does)
    return tuple(Job(role, task_from(role, tasks[role])) for role in roles_from(tasks))


def accepted(name: str) -> str | None:
    """Die Rolle, wenn es sie so geben darf. Für Namen, die nicht der Nutzer eben eingab."""
    try:
        return roles_from([name])[0]
    except RolesRefusedError:
        return None


def folders_of(roles: Iterable[str]) -> Mapping[str, str]:
    """Je Rolle ihr Ordner unterhalb von `docs`, jeder nur einmal: aus „Prüfer“ wird `pruefer`."""
    folders: dict[str, str] = {}
    for role in roles:
        folders[role] = free_folder(role, folders.values())
    return folders


def free_folder(role: str, taken: Iterable[str]) -> str:
    """Einer, den noch keine andere Rolle hat. Windows unterscheidet dabei keine Großbuchstaben."""
    others = {folder.casefold() for folder in taken}
    plain = _folder(role)
    folder, number = plain, 2
    while folder in others:
        folder, number = f"{plain}-{number}", number + 1
    return folder


def _folder(role: str) -> str:
    letters = unicodedata.normalize("NFKD", role.casefold().translate(_UMLAUTS))
    name = "-".join(re.findall(r"[^\W_]+", re.sub(r"[\u0300-\u036f]", "", letters)))
    if not name or _RESERVED.fullmatch(name):
        return f"rolle-{name}".rstrip("-")  # kein Text: Name eines Ordners.
    return name
