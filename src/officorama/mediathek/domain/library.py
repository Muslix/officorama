"""Die geordnete Mediathek eines Projekts."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from hashlib import sha256

from officorama.mediathek.domain.bundles import Entry, bundled, order_of
from officorama.mediathek.domain.media import File, Kind, may_move
from officorama.mediathek.domain.order import Group, Order, group_at, group_of


@dataclass(frozen=True, slots=True)
class Shelf:
    group: Group
    entries: tuple[Entry, ...]
    """Nach Namen. Was beieinander gehört, steht beieinander."""


@dataclass(frozen=True)
class Library:
    shelves: tuple[Shelf, ...] = ()
    hidden: tuple[Group, ...] = ()
    """Was der Nutzer ausgeblendet hat. Zu sehen und zu haben ist daraus nichts."""
    complete: bool = True
    """`False`, wenn es mehr gibt, als das Büro liest."""
    missing: tuple[Group, ...] = ()
    """Dazugenommene Ordner, die gerade nicht da sind."""

    @cached_property
    def entries(self) -> Mapping[str, Entry]:
        return {entry.id: entry for shelf in self.shelves for entry in shelf.entries}

    @cached_property
    def homes(self) -> Mapping[str, Group]:
        """Je Kennung eines Eintrags."""
        return {entry.id: shelf.group for shelf in self.shelves for entry in shelf.entries}

    @cached_property
    def files(self) -> Mapping[str, File]:
        """Je Kennung. Nur was hier steht, bekommt die Seite."""
        return {file.id: file for entry in self.entries.values() for file in entry.files}

    @cached_property
    def groups(self) -> Mapping[str, Group]:
        shown = (shelf.group for shelf in self.shelves)
        return {group.id: group for group in (*self.missing, *self.hidden, *shown)}

    @cached_property
    def doubtful(self) -> tuple[File, ...]:
        """Bilder, die sich bewegen könnten. Die Bögen eines Sprites gehören nicht dazu."""
        pictures = (entry for entry in self.entries.values() if entry.kind is Kind.IMAGE)
        files = (member.file for entry in pictures for member in entry.members)
        return tuple(file for file in files if may_move(file.path))

    def with_moving(self, files: Collection[File]) -> Library:
        """Bewegt sich eine Datei eines Bildes, ist es ein Film. Seine Kennung bleibt, und mit ihr
        bleiben Urteil und „gesehen“."""

        def told(entry: Entry) -> Entry:
            moves = any(member.file in files for member in entry.members)
            return replace(entry, kind=Kind.FILM) if moves else entry

        shelves = (Shelf(each.group, tuple(map(told, each.entries))) for each in self.shelves)
        return replace(self, shelves=tuple(shelves))

    @cached_property
    def mark(self) -> str:
        """Ändert sich genau dann, wenn die Seite etwas anderes zeigen müsste."""
        content = sha256()
        for shelf in self.shelves:
            content.update(repr((shelf.group, shelf.entries)).encode("utf-8", "surrogatepass"))
        content.update(repr((self.hidden, self.complete, self.missing)).encode())
        return content.hexdigest()[:16]


def arranged(
    files: Sequence[File],
    descriptions: Iterable[File],
    order: Order,
    *,
    complete: bool = True,
    missing: Sequence[str] = (),
) -> Library:
    groups: dict[Group, list[Entry]] = {}
    homes: dict[str, Group] = {}
    folders = {file.folder for file in files}
    hidden = {folder for folder in folders if order.hides(folder)}
    for entry in bundled([file for file in files if file.folder not in hidden], descriptions):
        home = homes.get(entry.folder) or group_of(entry.folder, order)
        homes[entry.folder] = home
        groups.setdefault(home, []).append(entry)
    for folder in order.added:  # Auch leer: Sonst wäre er nicht wieder loszuwerden.
        if folder not in missing and not order.hides(folder):
            groups.setdefault(group_at(folder, order), [])
    shelves = [
        Shelf(group, tuple(sorted(entries, key=lambda each: (order_of(each.name), each.folder))))
        for group, entries in groups.items()
    ]
    return Library(
        tuple(sorted(shelves, key=lambda each: (order_of(each.group.name), each.group.folder))),
        tuple(group_at(folder, order) for folder in order.hidden),
        complete,
        tuple(group_at(folder, order) for folder in missing if not order.hides(folder)),
    )
