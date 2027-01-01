"""Was in einem Projekt entsteht und welches Team dazu passt (docs/spec.md, 10).

Erkannt wird es nur an den Namen in den oberen zwei Ebenen. Keine Datei wird dafür geöffnet.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from itertools import groupby
from pathlib import PurePosixPath

from officorama.shared.language import Language
from officorama.team.domain.founding import Kind, first_two, suggested

_GAMES = ("project.godot", "*.uproject")
_SETTINGS, _ASSETS = "projectsettings/", "assets/"
"""Diese Ordner hat jedes Projekt von Unity nebeneinander."""
_SOFTWARE = (
    *("package.json", "deno.json", "pyproject.toml", "requirements.txt", "setup.py", "cargo.toml"),
    *("go.mod", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json", "gemfile"),
    *("mix.exs", "pubspec.yaml", "package.swift", "cmakelists.txt", "*.slnx", "*.sln", "*.csproj"),
)
_SOFTWARE_FOLDERS = ("*.xcodeproj", "*.xcworkspace")
"""Für Xcode ist ein Projekt ein Ordner."""
_PAGE = ("index.html",)
"""Zählt ganz oben und in `_PAGE_FOLDERS`: Woanders ist es oft eine Ausgabe."""
_PAGE_FOLDERS = ("public", "www", "htdocs", "web", "src")
_CODE = (
    *(".py", ".js", ".mjs", ".ts", ".jsx", ".tsx", ".php", ".rb", ".go", ".rs", ".swift", ".kt"),
    *(".java", ".cs", ".c", ".cpp", ".lua", ".sh", ".ps1"),
)
_DOCUMENTS = (
    *(".md", ".markdown", ".txt", ".rst", ".adoc", ".doc", ".docx", ".odt", ".rtf", ".pdf"),
    *(".tex", ".bib", ".epub", ".ppt", ".pptx", ".odp"),
)
_BESIDE = (
    *(".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".tif", ".tiff", ".heic"),
    *(".csv", ".xls", ".xlsx", ".ods", ".ini", ".lnk", ".db"),
)
"""Bilder und Tabellen liegen neben Texten wie neben Programmen und sagen nichts."""
_ANYWHERE = ("readme", "license", "licence", "changelog", "contributing", "claude", "agents")
"""Diese Dokumente hat jedes Projekt."""
_FEWEST_DOCUMENTS = 3
_ALMOST_ONLY = 0.8
_SOUNDS = (".wav", ".ogg", ".mp3", ".flac", ".aif", ".aiff", ".m4a", ".opus")
_SOUND_FOLDERS = (
    *("audio", "sound", "sounds", "sfx", "music", "musik", "ton"),
    *("töne", "klänge"),  # kein Text: Namen von Ordnern.
)


@dataclass(frozen=True, slots=True)
class Proposal:
    kind: Kind
    teams: Mapping[Kind, tuple[str, ...]]
    """Je Art die Rollen, die hier passen: Der Nutzer darf die Art umstellen."""
    first_two: Mapping[Kind, tuple[str, ...]]
    because: str = ""
    """Die Datei oder der Ordner, woran die Art zu erkennen war; leer, wenn an nichts Einzelnem."""
    empty: bool = False
    """Hier liegt noch gar nichts."""

    @property
    def roles(self) -> tuple[str, ...]:
        """Das Team zu der Art, die hier zu erkennen ist."""
        return self.teams[self.kind]


def proposal(names: Sequence[str] | None, language: Language = Language.GERMAN) -> Proposal:
    """`names` sind Pfade mit `/`, Ordner enden damit; `None`: Der Ordner ließ sich nicht lesen."""
    seen = sorted(names or (), key=lambda name: (_level(name), name.casefold()))
    kind, because = _kind_of(seen)
    teams = suggested(language, sound=any(map(_sounds, seen)))
    pairs = {each: first_two(each, language) for each in Kind}
    return Proposal(kind, teams, pairs, because, empty=names is not None and not seen)


def _kind_of(names: Sequence[str]) -> tuple[Kind, str]:
    """Was weiter oben liegt, geht vor: Eine Webseite mit einem Spiel in `demo` ist kein Spiel.
    Nebeneinander hat ein Spiel oft auch Dateien eines Programms und ein Programm oft viele
    Dokumente. Darum gilt diese Reihenfolge."""
    for _, level in groupby(names, _level):
        here = list(level)
        files = [name for name in here if not name.endswith("/")]
        if found := _first(files, _GAMES) or _unity(here):
            return Kind.GAME, found
        folders = [name.removesuffix("/") for name in here if name.endswith("/")]
        pages = [name for name in files if _is_for_pages(name)]
        if found := (
            _first(files, _SOFTWARE) or _first(folders, _SOFTWARE_FOLDERS) or _first(pages, _PAGE)
        ):
            return Kind.SOFTWARE, found
    files = [name for name in names if not name.endswith("/")]
    if _almost_only_documents(files):
        return Kind.TEXTS, ""
    if found := _mostly_code(files):
        return Kind.SOFTWARE, found
    return Kind.UNCLEAR, ""


def _first(files: Iterable[str], patterns: Sequence[str]) -> str:
    """Die erste, auf die eines passt, also die am weitesten oben."""
    for file in files:
        if any(fnmatchcase(_last(file), pattern) for pattern in patterns):
            return file
    return ""


def _unity(names: Sequence[str]) -> str:
    known = {name.casefold() for name in names}
    for name in names:
        folded = name.casefold()
        if folded.endswith(_SETTINGS) and folded.removesuffix(_SETTINGS) + _ASSETS in known:
            return name.removesuffix("/")
    return ""


def _is_for_pages(name: str) -> bool:
    folder = name.rpartition("/")[0].casefold()
    return not folder or folder in _PAGE_FOLDERS


def _telling(files: Iterable[str]) -> list[str]:
    """Die Endungen aller Dateien, die etwas über das Projekt sagen."""
    named = [PurePosixPath(_last(file)) for file in files]
    return [
        each.suffix for each in named if each.suffix not in _BESIDE and each.stem not in _ANYWHERE
    ]


def _documents(files: Iterable[str]) -> int:
    return sum(suffix in _DOCUMENTS for suffix in _telling(files))


def _almost_only_documents(files: Sequence[str]) -> bool:
    documents = _documents(files)
    return documents >= _FEWEST_DOCUMENTS and documents >= _ALMOST_ONLY * len(_telling(files))


def _mostly_code(files: Sequence[str]) -> str:
    """Die erste Datei mit Code; leer, wenn sie nur neben vielen Dokumenten liegt."""
    code = [file for file in files if PurePosixPath(_last(file)).suffix in _CODE]
    documents = _documents(files)
    return code[0] if code and (documents < _FEWEST_DOCUMENTS or len(code) >= documents) else ""


def _sounds(name: str) -> bool:
    if name.endswith("/"):
        return _last(name) in _SOUND_FOLDERS
    return PurePosixPath(_last(name)).suffix in _SOUNDS


def _last(name: str) -> str:
    return name.rstrip("/").rpartition("/")[2].casefold()


def _level(name: str) -> int:
    return name.rstrip("/").count("/")
