"""Was jede Sitzung bis zur ersten Arbeit las, und welche Dateien dafür zu groß geworden sind
(docs/adr/0040-einstieg.md)."""

import re
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import PureWindowsPath

from officorama.buero.domain.overlaps import SHARED_FILES, is_shared
from officorama.sitzungen.domain.beginning import Beginning

LARGEST = 10 * 1024
"""So viele Bytes darf eine Datei haben, die Sitzungen beim Anfangen lesen."""
_ALWAYS_READ = "CLAUDE.md"
"""Die liest Claude Code selbst, darum steht sie in keinem Protokoll."""
_GIT_BASH = re.compile(r"^/([A-Za-z])/")


@dataclass(frozen=True, slots=True)
class StartFile:
    name: str
    """Vom Ordner der Sitzung aus; liegt sie woanders, nur ihr Name."""
    tokens: int


@dataclass(frozen=True, slots=True)
class Start:
    session: str
    base: int
    """Was schon vor der ersten Antwort im Kontext stand."""
    read: int
    """Was bis zur ersten Arbeit dazukam."""
    files: tuple[StartFile, ...]
    """Die größte zuerst."""
    done: bool
    inside: frozenset[str] = frozenset()
    """Welche Dateien davon im Projekt liegen, jede für sich."""


@dataclass(frozen=True, slots=True)
class Grown:
    """Eine Datei, die zu groß geworden ist."""

    name: str
    size: int
    """In Bytes."""

    @property
    def kilobytes(self) -> int:
        """Aufgerundet: „10 KB groß, höchstens 10 KB“ verstünde niemand."""
        return -(-self.size // 1024)


def start_of(session: str, begun: Beginning, folder: str) -> Start:
    within = {name: _within(name, folder) for file in begun.files for name in file.names}
    return Start(
        session,
        begun.base,
        begun.read,
        tuple(
            StartFile(
                " + ".join(within[name] or PureWindowsPath(name).name for name in file.names),
                file.tokens,
            )
            for file in begun.files
        ),
        begun.done,
        frozenset(name for name in within.values() if name),
    )


def grown(
    starts: Sequence[Start],
    size: Callable[[str], int | None],
    outlived: Collection[str] = (),
) -> tuple[Grown, ...]:
    """Eine Datei des Teams zählt, sobald eine Sitzung sie beim Anfangen las, jede andere ab
    zweien: Was nur eine liest, gehört wohl zu ihrer Aufgabe. `size` ist `None`, wenn es sie nicht
    gibt. `outlived`: Diese gelten nicht mehr, also muss sie auch niemand aufteilen."""
    if not starts:
        return ()
    readers = Counter(name for start in starts for name in start.inside)
    wanted = {name for name, count in readers.items() if count > 1 or is_shared(name, SHARED_FILES)}
    gone = {name.casefold() for name in outlived}
    wanted = {name for name in wanted if _is_text(name) and name.casefold() not in gone}
    return tuple(_too_large({_ALWAYS_READ, *wanted}, size))


def _too_large(names: Iterable[str], size: Callable[[str], int | None]) -> Iterable[Grown]:
    found = [Grown(name, size(name) or 0) for name in names]
    return sorted(
        (each for each in found if each.size > LARGEST), key=lambda each: (-each.size, each.name)
    )


def _is_text(name: str) -> bool:
    """Code wächst aus anderen Gründen und lässt sich nicht so aufteilen."""
    return name.casefold().endswith(".md")


def _within(file: str, folder: str) -> str | None:
    """Der Weg vom Ordner zur Datei, mit `/`; `None`, wenn sie nicht darin liegt."""
    whole = PureWindowsPath(folder, _GIT_BASH.sub(r"\1:/", file))
    if not folder or ".." in whole.parts or not whole.is_relative_to(folder):
        return None
    return whole.relative_to(folder).as_posix()
