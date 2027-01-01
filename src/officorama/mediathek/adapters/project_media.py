"""Bilder, Klänge und Filme im Ordner eines Projekts. Nur lesend (docs/adr/0039)."""

import contextlib
import os
import stat
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from officorama.mediathek.adapters.motion import moves
from officorama.mediathek.domain.bundles import SNIFFED, is_description
from officorama.mediathek.domain.credits import NAME as CREDITS
from officorama.mediathek.domain.details import Made
from officorama.mediathek.domain.media import (
    WORKTREES,
    File,
    Opened,
    is_absolute,
    is_below,
    kind_of,
    suffix_of,
)
from officorama.mediathek.domain.mentions import is_text
from officorama.mediathek.domain.naming import Ground
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import FolderRefusedError, GoneError, UnreadableError
from officorama.mediathek.ports.project import Find, Found, Project, Spot, Written
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError

PATIENCE = 8.0
"""Sekunden für einen Aufruf von Git."""
MOST = 10_000
"""So viele Dateien zeigt die Mediathek höchstens."""
MOST_SEEN = 100_000
LONGEST_WALK = 5.0
"""Ohne Git: So viele Einträge und Sekunden weit sieht das Büro in einen Ordner."""
SETTLES = 2_000_000_000
"""Nanosekunden. So grob misst manches Dateisystem, wann sich ein Ordner änderte."""
UNSETTLED = -1
ASKED = 50
"""Nach so vielen Dateien eines Eintrags fragt das Büro Git, die neuesten zuerst. Eine Zeile mit
allen wäre Windows zu lang."""

_SKIPPED = frozenset({"node_modules", "__pycache__"})


@dataclass(frozen=True, slots=True)
class _Seen:
    paths: list[str]
    complete: bool = True


class ProjectMedia(Project):
    def __init__(
        self,
        folder: Path,
        open_file: Callable[[Path], BinaryIO],
        there: Callable[[Iterable[str]], frozenset[str]],
        with_git: bool = True,
    ) -> None:
        """`there` sagt, welche Ordner da sind, ohne an einem fehlenden Laufwerk zu hängen."""
        self._folder = folder
        self._open = open_file
        self._there = there
        self._with_git = with_git
        self._sprites: dict[File, bool] = {}
        """Je JSON, ob sie ein Sprite beschreibt. Mit der Größe und Zeit, zu der das galt."""
        self._moving: dict[File, bool] = {}
        """Ebenso je Bild, ob es sich bewegt."""

    def find(self, order: Order) -> Found:
        begun = time.time_ns()
        own = self._listed()
        missing = self._missing(order)
        paths = {path.casefold(): path for path in own.paths if _matters(path)}
        complete = own.complete
        for folder in order.added:
            if folder not in missing:
                seen = _walked(self._at(folder), folder)
                complete &= seen.complete
                paths |= {path.casefold(): path for path in seen.paths if _matters(path)}
        media = [path for path in paths.values() if kind_of(path)]
        folders = {path.rpartition("/")[0] for path in media}
        folders = {folder for folder in folders if not order.hides(folder)}
        media = [path for path in media if path.rpartition("/")[0] in folders]
        beside = [
            path
            for path in paths.values()
            if suffix_of(path) == ".json" and path.rpartition("/")[0] in folders
        ]
        # Auch aus einem ausgeblendeten Ordner: Sie gilt für alles darunter.
        credits = [path for path in paths.values() if _name(path).casefold() == CREDITS]
        described = tuple(self._files(beside, order))
        self._sprites = self._told(self._sprites, described, order, _describes)
        return Found(
            files=tuple(self._files(media[:MOST], order)),
            descriptions=tuple(file for file, sprite in self._sprites.items() if sprite),
            credits=tuple(self._files(credits, order)),
            complete=complete and len(media) <= MOST,
            missing=missing,
            folders=tuple(self._watched(folders, set(order.added).difference(missing), begun)),
        )

    def moving(self, files: Sequence[File], order: Order) -> frozenset[File]:
        self._moving = self._told(self._moving, files, order, moves)
        return frozenset(file for file, told in self._moving.items() if told)

    def written(self, order: Order) -> Written:
        """Nur aus dem Projekt selbst: In einem dazugenommenen Ordner liegt kein Code davon."""
        own = self._listed()
        paths = [path for path in own.paths if not is_below(path, WORKTREES)]
        texts = (path for path in paths if is_text(path) and _name(path).casefold() != CREDITS)
        media = tuple(path for path in paths if kind_of(path))
        return Written(tuple(self._files(texts, order)), media, own.complete)

    def at(self, path: str) -> File | None:
        return self._stat(path)

    def finder(self, order: Order) -> Find:
        return self.finder_called(str(self._folder), order)

    def finder_called(self, name: str, order: Order) -> Find:
        """`name`: So heißt der Ordner des Projekts in den Texten."""
        ground = Ground(name, order.added)
        there: dict[str, bool] = {}

        def find(written: str) -> Spot | None:
            path = ground.path_of(written)
            if path is None:
                return None
            home = _home(path, order)
            if home not in there:
                there[home] = bool(self._there([str(self._at(home))]))
            return Spot(path, self._shown(path, order) if there[home] else None)

        return find

    def _shown(self, path: str, order: Order) -> File | None:
        """Nur was `open` auch herausgäbe."""
        try:
            real = self._inside(path, order)
        except OSError, ValueError:
            return None
        if real is None or suffix_of(real.name) != suffix_of(path):
            return None
        return self._stat(path)

    def unchanged(self, found: Found, order: Order) -> bool:
        if self._missing(order) != found.missing:
            return False
        if any(_changed(self._at(folder)) != before for folder, before in found.folders):
            return False
        return all(
            self._stat(file.path) == file
            for file in (*found.files, *found.descriptions, *found.credits)
        )

    def open(self, file: File, order: Order) -> Opened:
        """Erst nachsehen, wohin der Pfad wirklich führt, dann genau das öffnen."""
        home = _home(file.path, order)
        if home and not self._there([str(self._at(home))]):
            raise GoneError
        return self._opened(file, order)

    def _opened(self, file: File, order: Order) -> Opened:
        real = self._inside(file.path, order)
        # Hinter `bild.png` darf keine Verknüpfung auf eine `.env` stecken.
        if real is None or suffix_of(real.name) != suffix_of(file.path):
            raise GoneError
        try:
            data = self._open(real)
        except OSError:
            raise GoneError from None
        about = os.fstat(data.fileno())
        if not stat.S_ISREG(about.st_mode):
            data.close()
            raise GoneError
        return Opened(data, about.st_size)

    def place(self, file: File, order: Order) -> Path:
        self.open(file, order).data.close()
        return self._at(file.path)  # `resolve` machte aus einem Netzlaufwerk seinen Server.

    def made(self, files: Sequence[File]) -> tuple[Made | None, bool]:
        newest = sorted(files, key=lambda file: file.changed_ns, reverse=True)
        paths = [file.path for file in newest if not is_absolute(file.path)][:ASKED]
        if not paths or not self._with_git:
            return None, False
        try:
            changed = self._git(
                *("--literal-pathspecs", "status", "--porcelain", "-z", "--untracked-files=all"),
                *("--no-renames", "--", *paths),
            )
        except GitError:
            return None, False
        try:
            # `--full-diff`: auch, was derselbe Commit unter `docs` ändert.
            written = self._git(
                *("--literal-pathspecs", "log", "-1", "--no-merges", "--format=%H%x00%at%x00%s"),
                *("--name-only", "--full-diff", "--relative", "--no-renames", "-z"),
                *("--no-show-signature", "--", *paths),
            )
        except GitError:
            # Ohne einen einzigen Commit ist alles neu. Sonst weiß es gerade niemand.
            return None, bool(changed) and self._without_commits()
        return _made(written), bool(changed)

    def folder(self, text: str) -> str:
        path = self._folder / text.strip().strip('"').strip()
        # `resolve` machte aus einem Netzlaufwerk seinen Server.
        path = Path(os.path.abspath(path))
        if path == self._folder or not self._there([str(path)]):
            raise FolderRefusedError
        if path.is_relative_to(self._folder):
            return path.relative_to(self._folder).as_posix()
        return path.as_posix()

    def _listed(self) -> _Seen:
        if not self._with_git:
            return _walked(self._folder, "")
        try:
            listed = self._git("ls-files", "-co", "--exclude-standard", "-z")
        except GitError as error:
            # Ohne Git liest es den Ordner selbst. Antwortet Git nur gerade nicht, stünde sonst auf
            # einmal alles da, was das Projekt ignoriert.
            if any((folder / ".git").exists() for folder in (self._folder, *self._folder.parents)):
                raise UnreadableError(str(error)) from error
            return _walked(self._folder, "")
        return _Seen(listed.split("\0"))

    def _git(self, *arguments: str) -> str:
        return run_git(self._folder, *arguments, patience=PATIENCE).decode("utf-8", "replace")

    def _without_commits(self) -> bool:
        asked = ("rev-parse", "--verify", "--quiet", "HEAD")
        try:
            return not run_git(self._folder, *asked, patience=PATIENCE, nothing=1)
        except GitError:
            return False

    def _files(self, paths: Iterable[str], order: Order) -> Iterator[File]:
        """Was gelöscht, ein Ordner oder eine Verknüpfung nach draußen ist, fehlt."""
        inside: dict[str, bool] = {}
        for path in paths:
            folder = path.rpartition("/")[0]
            if folder not in inside:
                inside[folder] = self._inside(folder, order) is not None
            if not inside[folder] or (file := self._stat(path)) is None:
                continue
            if self._at(path).is_symlink() and self._inside(path, order) is None:
                continue
            yield file

    def _stat(self, path: str) -> File | None:
        try:
            about = self._at(path).stat()
        except OSError:
            return None
        regular = stat.S_ISREG(about.st_mode)
        return File(path, about.st_size, about.st_mtime_ns) if regular else None

    def _inside(self, path: str, order: Order) -> Path | None:
        """Wohin der Pfad führt; `None`, wenn das außerhalb liegt."""
        root = os.path.realpath(self._at(_home(path, order)))
        real = Path(os.path.realpath(self._at(path)))
        return real if real.is_relative_to(root) else None

    def _at(self, path: str) -> Path:
        return self._folder / path

    def _told(
        self,
        known: Mapping[File, bool],
        files: Iterable[File],
        order: Order,
        look: Callable[[BinaryIO], bool],
    ) -> dict[File, bool]:
        """Was `look` zu jeder Datei sagt; gelesen wird nur, was noch nicht bekannt ist. Eine, die
        sich gerade nicht lesen lässt, fehlt: Beim nächsten Mal geht es vielleicht."""
        told: dict[File, bool] = {}
        for file in files:
            if file in known:
                told[file] = known[file]
                continue
            with contextlib.suppress(GoneError, OSError), self._opened(file, order).data as data:
                told[file] = look(data)
        return told

    def _missing(self, order: Order) -> tuple[str, ...]:
        """Nur `there` darf danach fragen: Jede andere Frage nach einem ausgeschalteten
        Netzlaufwerk hielte die ganze Mediathek auf."""
        places = {folder: str(self._at(folder)) for folder in order.added}
        there = self._there(places.values())
        return tuple(folder for folder, place in places.items() if place not in there)

    def _watched(
        self, folders: Iterable[str], added: set[str], begun: int
    ) -> Iterator[tuple[str, int]]:
        """Kommt etwas dazu oder geht etwas, ändert sich die Zeit seines Ordners. Was sich beim
        Lesen noch tat, steht vielleicht nicht in der Liste: Dann gilt der Ordner als geändert, bis
        er zur Ruhe kommt."""
        watched = {"", *added}
        for folder in folders:
            while folder and folder not in watched:
                watched.add(folder)
                folder = folder.rpartition("/")[0]
        for folder in sorted(watched):
            changed = _changed(self._at(folder))
            # Eine Zeit weit in der Zukunft hat nichts mit jetzt zu tun.
            fresh = begun - SETTLES <= changed <= time.time_ns() + SETTLES
            yield folder, UNSETTLED if fresh else changed


def _describes(data: BinaryIO) -> bool:
    return is_description(data.read(SNIFFED))


def _name(path: str) -> str:
    return path.rpartition("/")[2]


def _home(path: str, order: Order) -> str:
    """Der dazugenommene Ordner, in dem es liegt; leer, wenn es das Projekt selbst ist."""
    return max((folder for folder in order.added if is_below(path, folder)), key=len, default="")


def _matters(path: str) -> bool:
    """In den Arbeitskopien liegt dasselbe noch einmal."""
    interesting = kind_of(path) or suffix_of(path) in {".json", ".md"}
    return bool(interesting) and not is_below(path, WORKTREES)


def _walked(root: Path, name: str) -> _Seen:
    """Was oben liegt, zuerst. Verknüpfungen und Verstecktes übergeht es."""
    end = time.monotonic() + LONGEST_WALK
    waiting, found, seen = deque([(root, name)]), list[str](), 0
    while waiting:
        folder, beginning = waiting.popleft()
        try:
            there = sorted(os.scandir(folder), key=lambda entry: entry.name)
        except OSError:  # Gelöscht oder gesperrt: Der Rest ist trotzdem etwas wert.
            continue
        for entry in there:
            seen += 1
            path = f"{beginning.rstrip('/')}/{entry.name}" if beginning else entry.name
            if entry.is_symlink() or entry.is_junction():
                continue
            if not entry.is_dir(follow_symlinks=False):
                found.append(path)
            elif not entry.name.startswith(".") and entry.name not in _SKIPPED:
                waiting.append((Path(entry.path), path))
        if seen > MOST_SEEN or time.monotonic() > end:
            return _Seen(found, complete=not waiting)
    return _Seen(found)


def _changed(folder: Path) -> int:
    """0, wenn er nicht mehr da ist."""
    try:
        return folder.stat().st_mtime_ns
    except OSError:
        return 0


def _made(written: str) -> Made | None:
    if not written:
        return None
    commit, at, title, *paths = written.split("\0")
    # Vor dem ersten Pfad steht noch ein Zeilenumbruch.
    changed = (path.removeprefix("\n") for path in paths)
    docs = tuple(path.removeprefix("docs/") for path in changed if path.startswith("docs/"))
    return Made(commit, datetime.fromtimestamp(int(at), UTC), title, docs)
