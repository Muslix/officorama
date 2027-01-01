"""Bilder, Klänge und Filme, die jemand am Board nennt (docs/adr/0067-dateien-am-board.md).

Auch die, die nicht in der Mediathek stehen. Heraus geht eine Datei nur, wenn ein Text sie vorher
nannte, und bei jedem Öffnen sieht das Büro neu nach, wohin der Pfad führt.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from threading import Lock

from officorama.mediathek.application.browsing import Browsing, drawable
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import (
    WORKTREES,
    File,
    Opened,
    is_below,
    media_type,
)
from officorama.mediathek.domain.naming import named_in
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import (
    FolderRefusedError,
    GoneError,
    UnknownMediumError,
    UnreadableError,
)
from officorama.mediathek.ports.project import Find

MOST_KEPT = 2_000
"""So viele genannte Dateien merkt sich das Büro je Projekt. Danach vergisst es die ältesten."""


@dataclass(frozen=True, slots=True)
class Exhibit:
    file: File
    written: tuple[str, ...]
    """So steht sie in den Texten."""
    gone: bool = False
    """Es gab sie, und jetzt gibt es sie nicht mehr."""


@dataclass(frozen=True, slots=True)
class Standing:
    """Wie es um eine genannte Datei gerade steht."""

    file: File
    entry: str | None
    """Ihr Eintrag in der Mediathek."""
    can_join: bool
    """Ob ihr Ordner in die Mediathek kann."""


class Seen:
    """Je Projekt die Dateien, die ein Text schon einmal nannte."""

    def __init__(self) -> None:
        self._paths: dict[str, str] = {}
        self._lock = Lock()

    def keep(self, file: File) -> None:
        with self._lock:
            self._paths.pop(file.id, None)
            self._paths[file.id] = file.path
            while len(self._paths) > MOST_KEPT:
                del self._paths[next(iter(self._paths))]

    def path(self, identifier: str) -> str | None:
        with self._lock:
            return self._paths.get(identifier)


class Look:
    """Für eine Anfrage: Jeden Pfad sieht es nur einmal nach."""

    def __init__(self, find: Find, seen: Seen) -> None:
        self._find = find
        self._seen = seen
        self._known: dict[str, Exhibit | None] = {}

    def exhibits(self, texts: Iterable[str], given: Sequence[str] = ()) -> tuple[Exhibit, ...]:
        """`given` nannte jemand ausdrücklich: Diese Dateien fehlen nie, auch wenn es sie nicht mehr
        gibt."""
        found = [(written, self._given(written)) for written in given]
        found += (pair for text in texts for pair in named_in(text, self._named).items())
        files: dict[str, Exhibit] = {}
        for written, exhibit in found:
            known = files.setdefault(exhibit.file.id, replace(exhibit, written=()))
            if written not in known.written:
                files[exhibit.file.id] = replace(known, written=(*known.written, written))
        return tuple(files.values())

    def _given(self, written: str) -> Exhibit:
        found = self._find(written)
        if found and found.file:
            self._seen.keep(found.file)
            return Exhibit(found.file, ())
        path = found.path if found else written.replace("\\", "/")
        return Exhibit(File(path, 0, 0), (), gone=True)

    def _named(self, written: str) -> Exhibit | None:
        if written not in self._known:
            self._known[written] = self._looked(written)
        return self._known[written]

    def _looked(self, written: str) -> Exhibit | None:
        found = self._find(written)
        if found is None:
            return None
        if found.file:
            self._seen.keep(found.file)
            return Exhibit(found.file, ())
        # Was es nie gab, ist nur ein Satz, der mit „.png“ endet.
        lost = File(found.path, 0, 0)
        return Exhibit(lost, (), gone=True) if self._seen.path(lost.id) else None


class Naming:
    """Aus jedem Thread. `place` ist der Ordner eines Projekts."""

    def __init__(self, browsing: Browsing) -> None:
        self._browsing = browsing
        self._seen: dict[str, Seen] = {}
        self._lock = Lock()

    def look(self, place: str, order: Order) -> Look:
        return Look(self._browsing.finder(place, order), self._of(place))

    def file(self, place: str, order: Order, identifier: str) -> tuple[File, str, Opened]:
        """Wie `Browsing.file`. Wirft `UnknownMediumError` und `GoneError`."""
        file = self._now(place, order, identifier)
        # Gemerkt wird nur, was eine Endung aus der Mediathek hat.
        kind = media_type(file.path) or "application/octet-stream"
        return file, kind, self._browsing.opened(place, order, file)

    def kept_preview(self, place: str, order: Order, identifier: str) -> bytes | None:
        return self._browsing.kept_of(place, drawable(self._now(place, order, identifier)))

    def preview(self, place: str, order: Order, identifier: str) -> bytes:
        file = drawable(self._now(place, order, identifier))
        return self._browsing.preview_of(place, order, file)

    def standing(self, place: str, order: Order, identifier: str) -> Standing:
        """Liest die Mediathek, wenn sie sich geändert hat."""
        file = self._now(place, order, identifier)
        try:
            library = self._browsing.follow(place, order)
        except UnreadableError:  # Zu sehen ist die Datei trotzdem.
            return Standing(file, None, can_join=False)
        entry = _entry_of(library, file)
        return Standing(file, entry, can_join=entry is None and _can_join(file))

    def folder(self, place: str, order: Order, identifier: str) -> str:
        """Der Ordner, der in die Mediathek soll. Wirft auch `FolderRefusedError`."""
        file = self._now(place, order, identifier)
        if not _can_join(file):
            raise FolderRefusedError
        return self._browsing.folder(place, file.folder)

    def _now(self, place: str, order: Order, identifier: str) -> File:
        path = self._of(place).path(identifier)
        if path is None:
            raise UnknownMediumError
        found = self._browsing.finder(place, order)(path)
        if found is None or found.file is None:
            raise GoneError
        return found.file

    def _of(self, place: str) -> Seen:
        with self._lock:
            return self._seen.setdefault(place, Seen())


def _entry_of(library: Library, file: File) -> str | None:
    return next(
        (
            entry.id
            for entry in library.entries.values()
            if any(each.id == file.id for each in entry.files)
        ),
        None,
    )


def _can_join(file: File) -> bool:
    """Ganz oben im Projekt gibt es keinen Ordner, den man dazunehmen könnte."""
    return bool(file.folder) and not is_below(file.path, WORKTREES)
