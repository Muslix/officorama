"""Welche Bilder, Klänge und Filme ein Text nennt (docs/adr/0067-dateien-am-board.md).

Ob ein Pfad in das Projekt führt, entscheidet zuerst sein Text allein. Erst danach fragt jemand die
Platte: Sonst genügte ein Satz am Board, damit das Büro ein fremdes Netzlaufwerk anspricht.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from officorama.mediathek.domain.media import SUFFIXES, is_absolute, kind_of

LONGEST = 400
"""So viele Zeichen vor der Endung kann ein Pfad beginnen."""
MOST_WORDS = 12
"""So viele Leerzeichen darf er enthalten."""
MOST_LOOKS = 2_000
"""So oft fragt ein Text höchstens nach einer Datei. Was danach kommt, bleibt Text."""
MOST_NAMED = 20
"""So viele Dateien zeigt ein Text höchstens."""

_ENDS = re.compile(
    rf"\.(?:{'|'.join(suffix[1:] for suffix in SUFFIXES)})(?![\w/\\]|\.\w)", re.IGNORECASE
)
_IMPOSSIBLE = re.compile(r'[\n\r\t<>"|?*]|(?<![A-Za-z]):|(?<=\w\w):|:(?![\\/])')
"""Steht in keinem Pfad unter Windows. Ein Doppelpunkt nur hinter dem Laufwerk."""
_DRIVE = re.compile(r"(?<!\w)[A-Za-z]:[\\/]")
_BEGINS = re.compile(r"(?<=[\s(\[{'`,;=„“”‚‘’»«])[^\s]")


@dataclass(frozen=True, slots=True)
class Ground:
    """Woraus das Büro etwas zeigt: der Ordner des Projekts und die dazugenommenen."""

    folder: str
    added: tuple[str, ...] = ()

    def path_of(self, written: str) -> str | None:
        """So geschrieben wie `File.path`; `None`, wenn es woandershin führt."""
        path = written.replace("\\", "/")
        root = self.folder.replace("\\", "/")
        whole = _flat(path if is_absolute(path) else f"{root}/{path}")
        if whole is None:
            return None
        if (rest := _rest(whole, root)) is not None:
            return rest
        for folder in self.added:
            if is_absolute(folder) and (rest := _rest(whole, folder)) is not None:
                return f"{folder.rstrip('/')}/{rest}"
        return None


def named_in[T](text: str, find: Callable[[str], T | None]) -> dict[str, T]:
    """Je Schreibweise, was `find` dazu fand, in der Reihenfolge des Textes. `find` bekommt alles,
    was ein Pfad sein könnte."""
    found: dict[str, T] = {}
    known: dict[str, T | None] = {}
    behind = 0
    for end in _ENDS.finditer(text):
        for begin in _beginnings(text, behind, end.start()):
            written = text[begin : end.end()]
            if written not in known:
                if len(known) >= MOST_LOOKS:
                    return found
                known[written] = find(written)
            if (there := known[written]) is not None:
                found[written] = there
                behind = end.end()
                break
        if len(found) >= MOST_NAMED:
            break
    return found


def _beginnings(text: str, behind: int, end: int) -> Iterator[int]:
    """Wo ein Pfad begonnen haben kann, der hier endet, das Längste zuerst: „Mein Spiel“ hat ein
    Leerzeichen, und der Satz davor auch."""
    first = max(behind, end - LONGEST)
    for wall in _IMPOSSIBLE.finditer(text, first, end):
        first = wall.end()
    begins = {found.start() for found in _BEGINS.finditer(text, first, end)}
    begins |= {found.start() for found in _DRIVE.finditer(text, first, end)}
    if first < end and not text[first].isspace():
        begins.add(first)
    yield from sorted(begins)[-MOST_WORDS - 1 :]


def _flat(path: str) -> str | None:
    """Ohne `.`, `..` und doppelte Striche. `None`, wenn es über die Wurzel hinausführt oder kein
    Pfad ist, den das Büro öffnet: `C:bild.png` hinge davon ab, wo jemand gerade steht."""
    drive = re.match(r"[A-Za-z]:/|/{1,2}", path)
    if drive is None or kind_of(path) is None:
        return None
    parts: list[str] = []
    for part in path[drive.end() :].split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part in {"", "."}:
            continue
        # Punkte und Leerzeichen am Ende wirft Windows weg: Aus „.. “ würde so wieder „..“.
        elif ":" in part or part[-1] in ". " or any(ord(sign) < ord(" ") for sign in part):
            return None
        else:
            parts.append(part)
    return drive[0] + "/".join(parts)


def _rest(whole: str, folder: str) -> str | None:
    beginning = f"{folder.rstrip('/')}/"
    if whole.casefold().startswith(beginning.casefold()):
        return whole[len(beginning) :]
    return None
