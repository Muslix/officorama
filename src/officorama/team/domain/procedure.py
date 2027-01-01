"""`ABLAUF.md` für die Übernahme: welche Rollen es gab und wann ein Rückblick fällig war."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from urllib.parse import unquote

from officorama.team.domain.founding import folders_of
from officorama.team.domain.markdown import (
    Row,
    Section,
    content,
    paragraphs,
    plain,
    rows,
    says_nothing,
    sections,
    words,
)
from officorama.team.domain.numbers import NUMBER, count
from officorama.team.domain.team import Job, Role

_FINISHED_TASKS = re.compile(
    r"\b(?:nach|alle|je|jeweils|ab|sobald|mindestens) "  # kein Text: Muster.
    r"(?:(?:je|jeweils|etwa|den|allen|ersten|weiteren|spaetestens|mindestens) )*"
    rf"{NUMBER} (?:\w+ )?aufgaben\b"
)
_ENGLISH_TASKS = re.compile(
    r"\b(?:after|every|each|once|at least) "
    r"(?:(?:each|every|about|the|first|further|at least) )*"
    rf"{NUMBER} (?:\w+ )?tasks\b"
)
_TOPICS = (
    (_FINISHED_TASKS, ("rueckblick", "meeting")),
    (_ENGLISH_TASKS, ("review", "meeting")),
)
"""Je Sprache der Satz und worum es darin geht. „Review“ in einer deutschen Datei meint etwas
anderes, darum gehören sie zusammen."""
_PAUSE = re.compile(r"([.;!?]\s|,\s|\b(?:und|and)\b)", re.I)
_TARGET = re.compile(r"\]\(\s*(?:<([^<>]+)>|([^)\s]+))")
_CODE = re.compile(r"`([^`]+)`")
_WHERE = ("Übergabe", "Ordner")  # kein Text: Spalten in `ABLAUF.md`.
"""Sagten früher, wo die Übergaben liegen. Heute findet das Büro damit nur noch alte Dateien."""
_ROLE = "Rolle"  # kein Text: ebenso.
_DOES = ("Aufgabe", "Aufgaben", "Zuständig", "Macht", "Was", "Wofür")  # kein Text: ebenso.
_UNDESCRIBED = "hier eintragen, wofür sie da ist"  # kein Text: So stand es früher in der Vorlage.
_FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f]')
"""In einem Ordnernamen von Windows nicht erlaubt. Schließt auch Laufwerke und Adressen aus."""


@dataclass(frozen=True, slots=True)
class Procedure:
    roles: tuple[Role, ...] = ()
    due: int | None = None
    """Nach so vielen Aufgaben war ein Rückblick fällig; `None`, wenn es dort nicht steht."""
    jobs: tuple[Job, ...] = ()
    old_folders: Mapping[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    """Je Rolle, wo unterhalb von `docs` ihre Übergabe von früher liegen kann, das
    Wahrscheinlichste zuerst."""


def read_procedure(text: str) -> Procedure:
    lines = content(text)
    named = [row for row in rows(lines) if row.text(_ROLE)]
    jobs: dict[str, Job] = {}
    for row in _of_roles(named):
        name = row.text(_ROLE)
        jobs.setdefault(name.casefold(), Job(name, _does(row)))
    folders = folders_of(job.role for job in jobs.values())
    return Procedure(
        tuple(Role(role, folder) for role, folder in folders.items()),
        _due(sections(lines)),
        tuple(jobs.values()),
        _old_folders([job.role for job in jobs.values()], named),
    )


def tells_roles(row: Row) -> bool:
    """Ob die Tabelle sagt, wofür jede Rolle da ist oder wo ihre Übergabe liegt."""
    return row.has(_ROLE) and row.has(*_DOES, *_WHERE)


def _of_roles(named: Sequence[Row]) -> Sequence[Row]:
    """Andere Tabellen nennen auch Rollen, etwa wer wann drankommt. Die der Rollen ist die erste, in
    der steht, wofür jede da ist. Vor langer Zeit stand dort nur ein Ordner."""
    fitting = [row for row in named if row.has(*_DOES)]
    if not fitting:
        return [row for row in named if row.has(*_WHERE)]
    return [row for row in fitting if row.header == fitting[0].header]


def _old_folders(roles: Sequence[str], named: Sequence[Row]) -> Mapping[str, tuple[str, ...]]:
    """Aus jeder Tabelle, die für eine Rolle einen Ordner nennt, auch wenn sie nicht mehr sagt,
    welche Rollen es gibt: Sonst ginge verloren, was dort noch liegt."""
    where = [row for row in named if row.has(*_WHERE)]
    names = {name.casefold(): name for name in (*(row.text(_ROLE) for row in where), *roles)}
    order = dict.fromkeys((*(role.casefold() for role in roles), *names))
    found = {key: list[str]() for key in order}
    for row in where:
        role, cell = row.text(_ROLE).casefold(), row.text(*_WHERE).casefold()
        if cell != role and cell in found:
            continue  # „Übergabe an“ nennt jemanden, keinen Ordner.
        if folder := _folder(row.raw(*_WHERE)):
            found[role].append(folder)
    own = folders_of(names[key] for key in order)
    return {
        role: tuple(dict.fromkeys((*found[role.casefold()], folder)))
        for role, folder in own.items()
    }


def _does(row: Row) -> str:
    does = row.text(*_DOES)
    return "" if says_nothing(does) or does == _UNDESCRIBED else does


def _folder(cell: str) -> str | None:
    """Aus `docs/spiel/`, `docs\\spiel\\UEBERGABE.md` oder einem Link wird `spiel`.

    Nie etwas außerhalb von `docs`: Was in der Datei steht, bestimmt, was wir lesen.
    """
    if link := _TARGET.search(cell):
        path = unquote(link[1] or link[2])
    elif code := _CODE.search(cell):
        path = code[1]
    else:
        path = plain(cell.replace("\\", "/")).split(" (")[0]
    parts = [part.strip() for part in path.split("#")[0].replace("\\", "/").split("/")]
    parts = [part for part in parts if part not in ("", ".")]
    names = [part.casefold() for part in parts]
    if "docs" in names:
        parts = parts[names.index("docs") + 1 :]
    while parts and parts[0] == "..":  # ein Link zählt ab `docs/team`
        parts = parts[1:]
    if parts and parts[-1].casefold().endswith(".md"):
        parts = parts[:-1]
    if any(part == ".." or not part.strip("-–— ") or _FORBIDDEN.search(part) for part in parts):
        return None
    return "/".join(parts) or None


def _due(parts: Sequence[Section]) -> int | None:
    """Die Zahl aus einem Satz wie „Nach fünf fertigen Aufgaben gibt es einen Rückblick“."""
    for counted, topics in _TOPICS:
        for part in parts:
            titled = any(topic in words(part.title) for topic in topics)
            for paragraph in paragraphs(part.lines):
                if number := _number_near(topics, counted, paragraph, titled=titled):
                    return number
    return None


def _number_near(
    topics: Sequence[str], counted: re.Pattern[str], paragraph: str, *, titled: bool
) -> int | None:
    """„Alle zwei Aufgaben Kuchen, nach fünf Aufgaben Rückblick“: Der eigene Satzteil zählt.

    Steht das Wort nur in der Überschrift (`titled`), gilt die erste Zahl.
    """
    said, places = _with_places(paragraph)
    topic = next((topic for topic in topics if topic in said), None)
    if not topic and not titled:
        return None
    at = [index for index, word in enumerate(said) if word == topic]
    text = " ".join(said)

    def away(match: re.Match[str]) -> tuple[int, int]:
        """Wie viele Satzteile und Wörter bis zum nächsten „Rückblick“."""
        first = text.count(" ", 0, match.start())
        last = first + match[0].count(" ")
        return min(
            ((abs(places[index] - places[last]), max(first - index, index - last)) for index in at),
            default=(0, 0),
        )

    found = [match for match in counted.finditer(text) if count(match[1])]
    return count(min(found, key=away)[1]) if found else None


def _with_places(paragraph: str) -> tuple[list[str], list[int]]:
    """Jedes Wort und sein Satzteil. Zwischen zwei Sätzen ist der Abstand größer als im Satz."""
    said: list[str] = []
    places: list[int] = []
    place = 0
    for index, piece in enumerate(_PAUSE.split(paragraph)):
        if index % 2:
            place += 100 if piece[0] in ".;!?" else 1
        found = words(piece)
        said += found
        places += [place] * len(found)
    return said, places
