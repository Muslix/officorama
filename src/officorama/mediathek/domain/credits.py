"""Woher fremdes Material kommt: `CREDITS.md`, wie Menschen sie schreiben: Tabelle oder Liste."""

import re
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase

from officorama.mediathek.domain.media import File, is_below
from officorama.team.domain.markdown import content, plain, rows, sections

NAME = "credits.md"
LONGEST = 300

_SOURCE = (
    *("Quelle", "Source", "Herkunft", "Autor", "Author", "Urheber", "By", "URL"),
    "Von",  # kein Text: So heißt eine Spalte.
)
_LICENCE = ("Lizenz", "License", "Licence")
_KNOWN = re.compile(
    r"\bCC[ -]?0\b|\bCC[ -]BY(?:-(?:NC|SA|ND))*(?:[ -]\d(?:\.\d)?)?"
    r"|\bpublic domain\b|\bgemeinfrei\b|\b(?:SIL )?OFL(?:[ -]\d\.\d)?"
    r"|\bMIT\b|\bApache[ -]2(?:\.0)?|\b[AL]?GPL(?:v?[ -]?\d(?:\.\d)?)?",
    re.IGNORECASE,
)
_NAMED = re.compile(r"[^\s`|,;()\[\]<>\"„“]+")
"""Was in einer Zeile ein Dateiname sein kann."""
_QUOTED = re.compile(r"`+([^`]+)`+")
_SEPARATOR = re.compile(r"[,;()\[\]<>\"„“]+")
_WILDCARD = re.compile(r"[*?]")
_EMPHASIS = re.compile(r"^(\*\*|__|\*|_)(.*[^.])\1$")
"""`**klick.ogg**`. Bei `*.ogg` und `*_loop.*` stehen die Sternchen für etwas."""
_BULLET = re.compile(r"^\s*(?:[-*+]\s+|[|#]+\s*)*")
_LINK = re.compile(r"https?://[^\s)>|]+[^\s)>|.,;:]")


@dataclass(frozen=True, slots=True)
class Credit:
    source: str | None
    licence: str | None


def credit_for(files: Sequence[File], text: str, above: bool = True) -> Credit | None:
    """`None`, wenn keine der Dateien darin steht. `above`: Die `CREDITS.md` liegt in einem Ordner
    über ihnen."""
    for section in sections(content(text)):
        for line in section.lines:
            if not any(_means(word, file, above) for word in _names(line) for file in files):
                continue
            around = [section.title, *(each for each in section.lines if not _lists(each))]
            return _from_table(section.lines, line) or _from_text(line, around)
    return None


def credited(files: Sequence[File], credits: File, text: str) -> frozenset[str]:
    """Die Pfade aller Dateien, die darin stehen. `credit_for` für jede einzeln zu fragen, dauerte
    bei Tausenden zu lang."""
    by_name: dict[str, list[File]] = defaultdict(list)
    for file in files:
        by_name[file.name.casefold()].append(file)
    lines = (line for section in sections(content(text)) for line in section.lines)
    found: set[str] = set()
    for word in {word for line in lines for word in _names(line)}:
        name = _written(word).rpartition("/")[2]
        many = not name or _WILDCARD.search(word)
        for file in files if many else by_name.get(name, ()):
            if _means(word, file, is_below(file.folder, credits.folder)):
                found.add(file.path)
    return frozenset(found)


def _names(line: str) -> Iterator[str]:
    """Was in der Zeile eine Datei meinen kann. `Wind Loop.ogg` in Backticks oder in einer Spalte
    ist ein Name und meint nicht `Loop.ogg`."""
    for quoted in _QUOTED.findall(line):
        yield from _each(quoted) if _files_in(quoted) > 1 else (quoted,)
    rest = _QUOTED.sub(",", line)
    if "|" not in rest:
        yield from _NAMED.findall(rest)
        return
    for cell in rest.split("|"):
        yield cell
        yield from _each(cell)


def _each(listed: str) -> Iterator[str]:
    for part in _SEPARATOR.split(listed):
        yield from part.split() if _files_in(part) > 1 else (part,)


def _files_in(text: str) -> int:
    return sum("." in word.strip(".:") or word.endswith("/") for word in _NAMED.findall(text))


def _means(word: str, file: File, above: bool) -> bool:
    """Der Name, ein Pfad, der so endet, `mg_*.ogg` oder ein Ordner mit `/` am Ende.

    Liegt die `CREDITS.md` woanders, meint `*.png` dort nicht die Bilder von hier: Dann gilt neben
    dem genauen Namen nur, was seinen Ordner vom Projekt aus nennt."""
    word, path = _written(word), file.path.casefold()
    if word.endswith("/"):
        return f"/{word}" in f"/{path}" if above else path.startswith(word)
    if "." not in word:
        return False
    pattern = word.replace("[", "[[]")  # `kiste[1].png` heißt wirklich so.
    if above or not _WILDCARD.search(word):
        return fnmatchcase(f"/{path}", f"*/{pattern}")
    return "/" in _WILDCARD.split(word)[0] and fnmatchcase(path, pattern)


def _written(word: str) -> str:
    word = _EMPHASIS.sub(r"\2", word.strip().lstrip(".:").rstrip(".:")).rstrip(".:")
    return word.replace("\\", "/").casefold().lstrip("/")


def _from_table(lines: Sequence[str], line: str) -> Credit | None:
    """`None`, wenn die Zeile in keiner Tabelle mit solchen Spalten steht."""
    if "|" not in line:
        return None
    for row in rows(lines):
        if row.has(*_SOURCE, *_LICENCE) and all(cell in line for cell in row.cells):
            source = row.text(*_SOURCE) and _linked(row.raw(*_SOURCE))
            return Credit(_short(source), _short(row.text(*_LICENCE)))
    return None


def _from_text(line: str, around: Sequence[str]) -> Credit:
    """Was die Zeile selbst nicht sagt, steht oft in der Überschrift oder im Absatz darüber."""
    licence = next((found[0] for each in (line, *around) if (found := _KNOWN.search(each))), None)
    link = next((found[0] for each in (line, *around) if (found := _LINK.search(each))), None)
    said = plain(_BULLET.sub("", line))
    title = around[0]
    return Credit(_short(" · ".join(each for each in (title, link or said) if each)), licence)


def _lists(line: str) -> bool:
    """Eine Zeile über andere Dateien."""
    return line.lstrip().startswith(("-", "*", "+", "|"))


def _linked(cell: str) -> str:
    """Bei `[Kenney](https://…)` beides: Der Name allein führt nirgendwohin."""
    link, name = _LINK.search(cell), plain(cell)
    return f"{name} · {link[0]}" if link and link[0] not in name else name


def _short(text: str) -> str | None:
    return text[:LONGEST] or None
