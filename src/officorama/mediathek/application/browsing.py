"""Die Mediathek eines Projekts: lesen, wenn jemand sie ansieht, und sonst nichts tun."""

import contextlib
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from threading import Lock

from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.credits import Credit, credit_for
from officorama.mediathek.domain.details import Details, Made, Measure
from officorama.mediathek.domain.library import Library, arranged
from officorama.mediathek.domain.media import (
    SVG,
    File,
    Kind,
    Opened,
    is_below,
    kind_of,
    media_type,
)
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import (
    GoneError,
    NoExplorerError,
    NoPreviewError,
    UnknownMediumError,
)
from officorama.mediathek.domain.sprites import (
    LARGEST_DESCRIPTION,
    Rest,
    Sprite,
    composed,
    still,
)
from officorama.mediathek.ports.explorer import Explorer
from officorama.mediathek.ports.pictures import Measuring, Previews
from officorama.mediathek.ports.project import Find, Found, Project
from officorama.mediathek.ports.versions import NoVersions, Versions

TRUSTED = 300.0
"""So viele Sekunden reicht es, nach bekannten Dateien und Ordnern zu sehen. Danach liest das Büro
alles neu, denn ein ganz neuer Ordner fällt sonst nicht auf."""
LARGEST_CREDITS = 1_000_000


@dataclass(slots=True)
class _Reading:
    order: Order
    found: Found
    library: Library
    at: float


class _Office:
    def __init__(self, project: Project, versions: Versions) -> None:
        self.project = project
        self.versions = versions
        self.lock = Lock()
        """Je Büro einer: Ein hängendes Laufwerk hält die anderen nicht auf."""
        self.reading: _Reading | None = None


class Browsing:
    """Aus jedem Thread. `place` ist der Ordner eines Projekts."""

    def __init__(
        self,
        project: Callable[[str], Project],
        previews: Previews,
        measure: Measuring,
        clock: Callable[[], float] = time.monotonic,
        explorer: Explorer | None = None,
        versions: Callable[[str], Versions] = lambda _: NoVersions(),
    ) -> None:
        self._project = project
        self._previews = previews
        self._measure = measure
        self._clock = clock
        self._explorer = explorer
        self._versions = versions
        self._offices: dict[str, _Office] = {}
        self._lock = Lock()

    def open(self, place: str, order: Order) -> Library:
        """Liest alles neu. Wirft `UnreadableError`."""
        office = self._office(place)
        with office.lock:
            return self._read(office, order).library

    def follow(self, place: str, order: Order) -> Library:
        """Für eine Mediathek, die offen ist: Hat sich nichts geändert, bleibt es beim Sehen."""
        office = self._office(place)
        with office.lock:
            known = office.reading
            if (
                known
                and known.order == order
                and self._clock() - known.at < TRUSTED
                and office.project.unchanged(known.found, order)
            ):
                return known.library
            return self._read(office, order).library

    def known(self, place: str, order: Order) -> Library:
        """Was die Seite zuletzt bekam."""
        return self._known(place, order)[1].library

    def fresh(self, place: str, order: Order) -> tuple[Project, Found, Library]:
        """Eben gelesen, für alles, was tiefer nachsieht als die Liste. Wirft `UnreadableError`."""
        office = self._office(place)
        with office.lock:
            reading = self._read(office, order)
            return office.project, reading.found, reading.library

    def file(self, place: str, order: Order, identifier: str) -> tuple[File, str, Opened]:
        """Die Datei, als was der Browser sie bekommt, und ihr Inhalt. Wirft `UnknownMediumError`
        und `GoneError`."""
        office, reading = self._known(place, order)
        file = reading.library.files.get(identifier)
        kind = file and media_type(file.path)
        if not file or not kind:
            raise UnknownMediumError
        return file, kind, office.project.open(file, order)

    def kept_preview(self, place: str, order: Order, identifier: str) -> bytes | None:
        """Ist noch keines da, macht es `preview`."""
        return self.kept_of(place, self._picture(place, order, identifier))

    def preview(self, place: str, order: Order, identifier: str) -> bytes:
        """Siehe `Previews.make`: immer nur eines auf einmal. Wirft auch, was `file` wirft."""
        return self.preview_of(place, order, self._picture(place, order, identifier))

    def finder(self, place: str, order: Order) -> Find:
        """Siehe `Project.finder`."""
        return self._office(place).project.finder(order)

    def opened(self, place: str, order: Order, file: File) -> Opened:
        """Auch, was nicht in der Liste steht. Wirft `GoneError`."""
        return self._office(place).project.open(file, order)

    def kept_of(self, place: str, picture: File) -> bytes | None:
        return self._previews.kept(place, picture)

    def preview_of(self, place: str, order: Order, picture: File) -> bytes:
        """Wirft `GoneError` und `NoPreviewError`."""
        # Während wir warteten, hat es vielleicht schon jemand gemacht.
        if kept := self._previews.kept(place, picture):
            return kept
        opened = self._office(place).project.open(picture, order)
        with opened.data as data:
            return self._previews.make(place, picture, data)

    def sprite(self, place: str, order: Order, identifier: str) -> Sprite:
        """Wie es zusammengesetzt wird. Wirft `UnknownMediumError`, wenn es kein Sprite ist, und
        `GoneError`."""
        project = self._office(place).project
        return self.compose(
            self.entry(place, order, identifier), lambda file: project.open(file, order)
        )

    def compose(self, entry: Entry, opened: Callable[[File], Opened]) -> Sprite:
        """Setzt ein Sprite aus dem zusammen, was `opened` herausgibt: von jetzt oder von früher.
        Wirft `UnknownMediumError`, wenn es keines ist, und `GoneError`."""
        files = [member.file for each in (entry, entry.rest) if each for member in each.members]
        return self._composed(entry, opened, self._measures(files, opened))

    def entry(self, place: str, order: Order, identifier: str) -> Entry:
        """Wirft `UnknownMediumError`."""
        entry = self._known(place, order)[1].library.entries.get(identifier)
        if entry is None:
            raise UnknownMediumError
        return entry

    def versions(self, place: str) -> Versions:
        """Frühere Fassungen, siehe `comparing.py`."""
        return self._office(place).versions

    def kept_sprite(self, place: str, order: Order, identifier: str) -> bytes | None:
        """Wie `kept_preview`, zusammengesetzt."""
        entry = self._described(place, order, identifier)
        return self._previews.kept(place, _together(entry))

    def draw_sprite(self, place: str, order: Order, identifier: str) -> bytes:
        """Lässt es sich nicht zusammensetzen, ist es das Bild, das am besten zeigt, was es ist."""
        entry = self._described(place, order, identifier)
        whole = _together(entry)
        if kept := self._previews.kept(place, whole):
            return kept
        sprite, project = self.sprite(place, order, identifier), self._office(place).project
        if sprite.trouble:
            return self.preview(place, order, entry.members[0].file.id)
        return self._previews.compose(
            place, whole, still(sprite), lambda file: project.open(file, order).data
        )

    def details(self, place: str, order: Order, identifier: str) -> Details:
        office, reading = self._known(place, order)
        entry = reading.library.entries.get(identifier)
        if entry is None:
            raise UnknownMediumError
        files = [member.file for member in entry.members]
        made, uncommitted = office.project.made(files)
        return Details(
            entry,
            reading.library.homes[entry.id],
            self._measures(files, lambda file: office.project.open(file, order)),
            made,
            uncommitted,
            self._credit(office.project, order, reading.found, entry),
        )

    def made(self, place: str, entry: Entry) -> tuple[Made | None, bool]:
        """Der letzte Commit eines Eintrags und ob seitdem etwas daran geändert ist."""
        return self._office(place).project.made([member.file for member in entry.members])

    def reveal(self, place: str, order: Order, entry: str, file: str) -> None:
        """Zeigt eine Datei dieses Eintrags im Explorer. Wirft `UnknownMediumError`, `GoneError` und
        `NoExplorerError`."""
        office, reading = self._known(place, order)
        known = reading.library.entries.get(entry)
        found = (
            next((each.file for each in known.members if each.file.id == file), None)
            if known
            else None
        )
        if found is None:
            raise UnknownMediumError
        path = office.project.place(found, order)
        if self._explorer is None:
            raise NoExplorerError
        try:
            self._explorer.show(path)
        except OSError:
            raise NoExplorerError from None

    def folder(self, place: str, text: str) -> str:
        """Siehe `Project.folder`."""
        return self._office(place).project.folder(text)

    def _office(self, place: str) -> _Office:
        with self._lock:
            if place not in self._offices:
                self._offices[place] = _Office(self._project(place), self._versions(place))
            return self._offices[place]

    def _read(self, office: _Office, order: Order) -> _Reading:
        at, found = self._clock(), office.project.find(order)
        still = arranged(
            found.files,
            found.descriptions,
            order,
            complete=found.complete,
            missing=found.missing,
        )
        library = still.with_moving(office.project.moving(still.doubtful, order))
        office.reading = _Reading(order, found, library, at)
        return office.reading

    def _known(self, place: str, order: Order) -> tuple[_Office, _Reading]:
        """Was die Seite zuletzt bekam. Für jedes Bild neu zu lesen, wäre viel zu teuer."""
        office = self._office(place)
        with office.lock:
            known = office.reading
            if known is None or known.order != order:
                known = self._read(office, order)
            return office, known

    def _composed(
        self,
        entry: Entry,
        opened: Callable[[File], Opened],
        measures: Mapping[str, Measure],
    ) -> Sprite:
        if entry.description is None:
            raise UnknownMediumError
        with opened(entry.description).data as data:
            written = data.read(LARGEST_DESCRIPTION + 1)
        if len(written) > LARGEST_DESCRIPTION:
            written = b""  # Abgeschnitten wäre sie ohnehin nicht zu lesen.
        rest = None
        if entry.rest:
            below = None
            if entry.rest.description:
                with contextlib.suppress(GoneError):  # Dann gilt es als Gebäude ohne JSON.
                    below = self._composed(entry.rest, opened, measures)
            rest = Rest(entry.rest, below)
        return composed(written, entry, measures, rest)

    def _described(self, place: str, order: Order, identifier: str) -> Entry:
        entry = self.entry(place, order, identifier)
        if entry.description is None:
            raise UnknownMediumError
        return entry

    def _picture(self, place: str, order: Order, identifier: str) -> File:
        file = self._known(place, order)[1].library.files.get(identifier)
        if file is None:
            raise UnknownMediumError
        return drawable(file)

    def _measures(
        self, files: list[File], opened: Callable[[File], Opened]
    ) -> Mapping[str, Measure]:
        measures: dict[str, Measure] = {}
        for file in files:
            try:
                found = opened(file)
            except GoneError:
                continue
            with found.data as data:
                measures[file.id] = self._measure(data, kind_of(file.path) or Kind.IMAGE)
        return measures

    def _credit(self, project: Project, order: Order, found: Found, entry: Entry) -> Credit | None:
        """Die `CREDITS.md` im nächsten Ordner darüber zuerst, dann die anderen."""

        def above(credits: File) -> bool:
            return is_below(entry.folder, credits.folder)

        def distance(credits: File) -> tuple[bool, int]:
            return not above(credits), -len(credits.folder)

        files = [member.file for member in entry.members]
        for each in sorted(found.credits, key=distance):
            try:
                with project.open(each, order).data as data:
                    text = data.read(LARGEST_CREDITS).decode("utf-8-sig", errors="replace")
            except GoneError, OSError:  # Auch, wenn das Laufwerk erst beim Lesen wegbricht.
                continue
            if credit := credit_for(files, text, above(each)):
                return credit
        return None


def drawable(file: File) -> File:
    """Wirft `NoPreviewError`, wenn es davon kein Vorschaubild gibt."""
    if kind_of(file.path) is not Kind.IMAGE or media_type(file.path) == SVG:
        raise NoPreviewError
    return file


def _together(entry: Entry) -> File:
    """Steht im Zwischenspeicher für alle Dateien eines Sprites: Ändert sich eine, ist es eine
    andere."""
    below = entry.rest.files if entry.rest else ()
    return File(f"sprite:{(*entry.files, *below)!r}", entry.size, entry.changed_ns)
