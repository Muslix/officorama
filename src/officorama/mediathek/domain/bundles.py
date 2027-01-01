"""Ein Ding ist ein Eintrag, nicht jede Datei.

`body_color` und `body_shadow` sind Ebenen, `cannon_1` bis `cannon_3` Varianten desselben Dings.
Sagt eine JSON, welche Bögen zu einem Sprite gehören, ist das ganze Sprite ein Eintrag.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from officorama.mediathek.domain.media import File, Kind, identifier, kind_of

LAYERS = ("color", "shadow", "team", "glow")
"""In dieser Reihenfolge; `color` zeigt das Ding selbst."""

_LAYER = re.compile(rf"(.+)_({'|'.join(LAYERS)})", re.IGNORECASE)
# Höchstens drei Ziffern: Sonst wären `messung_2025` und `messung_2026` dasselbe Ding.
_VARIANT = re.compile(r"(.+?)[_-](\d{1,3})")
_PART = re.compile(r"\d+|[^\W\d_]+")
_FIRST_SHEETS = ("body", "idle")
"""Daran erkennt man ein Sprite am ehesten."""
_PICTURES = (Kind.IMAGE, Kind.SPRITE)
_WORK = "_work"
"""So endet der Name einer Arbeitsszene. Sie läuft über dem Gebäude, das davor steht."""
_PREVIEW = "preview"
"""So heißen fertige Vorschaubögen. Sie zeigen ein Sprite, gehören aber nicht zu seinen Bögen."""


SNIFFED = 65_536
"""So weit vorn steht in einer JSON, ob sie ein Sprite beschreibt. Ganz sind manche sehr groß."""
_SPRITE_MARKS = (b'"sheets"', b'"cell_size"')


def is_description(data: bytes) -> bool:
    """Ob eine JSON ein Sprite beschreibt."""
    return any(mark in data[:SNIFFED] for mark in _SPRITE_MARKS)


@dataclass(frozen=True, slots=True)
class Member:
    """Eine Datei und was sie an ihrem Ding ist."""

    file: File
    sheet: str
    """Der Name ohne Ebene und Variante: `walk` bei `walk_color.png`."""
    layer: str | None = None
    variant: int | None = None


@dataclass(frozen=True, slots=True)
class Entry:
    id: str
    name: str
    kind: Kind
    folder: str
    members: tuple[Member, ...]
    """Mindestens eine. Die erste zeigt am besten, was es ist."""
    description: File | None = None
    """Die JSON eines Sprites."""
    belongs_to: str | None = None
    """Kennung des Dings, neben dem es steht: `gun_works` bei `gun_works_build`."""
    rest: Entry | None = None
    """Das ruhende Gebäude unter einer Arbeitsszene: `gun_works` bei `gun_works_work`."""

    @property
    def size(self) -> int:
        return sum(member.file.size for member in self.members)

    @property
    def changed_ns(self) -> int:
        return max(member.file.changed_ns for member in self.members)

    @property
    def files(self) -> tuple[File, ...]:
        beside = (self.description,) if self.description else ()
        return (*(member.file for member in self.members), *beside)

    @property
    def is_preview(self) -> bool:
        return self.description is None and self.name.casefold().startswith(_PREVIEW)

    @property
    def described_ns(self) -> int | None:
        """Wann sich zuletzt änderte, was sein Bild außer seinen eigenen Bögen ausmacht."""
        if self.description is None:
            return None
        below = self.rest.files if self.rest else ()
        return max(file.changed_ns for file in (self.description, *below))


def bundled(files: Iterable[File], descriptions: Iterable[File]) -> list[Entry]:
    """`descriptions` sind JSON-Dateien, die Sprites beschreiben."""
    by_folder: dict[str, list[File]] = defaultdict(list)
    for file in files:
        by_folder[file.folder].append(file)
    beside: dict[str, list[File]] = defaultdict(list)
    for file in descriptions:
        beside[file.folder].append(file)
    entries: list[Entry] = []
    for folder, there in by_folder.items():
        entries += _related(list(_in_folder(folder, there, beside.get(folder, ()))))
    return entries


def order_of(name: str) -> tuple[tuple[bool, int, str], ...]:
    """Zum Sortieren: `gun_works_build` direkt nach `gun_works`, `kiste_10` nach `kiste_9`."""
    parts = _PART.findall(name.casefold())
    # Nicht `isdigit`: Das gilt auch für `²` und `①`, und die sind für `int` keine Zahlen.
    numbers = [int(part) if part.isdecimal() else None for part in parts]
    return tuple(
        (number is None, number or 0, part) for number, part in zip(numbers, parts, strict=True)
    )


def _in_folder(folder: str, files: Sequence[File], beside: Sequence[File]) -> Iterable[Entry]:
    sprites: dict[File, list[File]] = defaultdict(list)
    loose: dict[tuple[Kind, str], list[Member]] = defaultdict(list)
    whole = _of_the_folder(folder, files, beside)
    for file in files:
        kind = kind_of(file.path) or Kind.IMAGE
        described = _description(file, beside) or whole if kind is Kind.IMAGE else None
        if described and not file.stem.casefold().startswith(_PREVIEW):
            sprites[described].append(file)
        else:
            member = _taken_apart(file)
            loose[kind, member.sheet.casefold()].append(member)
    for described, sheets in sprites.items():
        name = (PurePosixPath(folder).name if described == whole else "") or described.stem
        members = _sorted([_taken_apart(file) for file in sheets], name)
        key = _key(folder, Kind.SPRITE, described.stem)
        yield Entry(key, name, Kind.SPRITE, folder, members, described)
    for (kind, sheet), members in loose.items():
        [first, *others] = _sorted(members, "")
        if not others and first.layer != LAYERS[0]:
            # Allein ist `dream_team` keine Ebene und `level_1` keine Variante.
            first = Member(first.file, first.file.stem)
        yield Entry(_key(folder, kind, sheet), first.sheet, kind, folder, (first, *others))


def _key(folder: str, kind: Kind, name: str) -> str:
    """Bild und Klang dürfen gleich heißen, ein Bild und ein Sprite auch."""
    return identifier(f"{kind}:{folder}/{name}")


def _taken_apart(file: File) -> Member:
    sheet, layer, variant = file.stem, None, None
    if found := _LAYER.fullmatch(sheet):
        sheet, layer = found[1], found[2].lower()
    if found := _VARIANT.fullmatch(sheet):
        sheet, variant = found[1], int(found[2])
    return Member(file, sheet, layer, variant)


def _sorted(members: Iterable[Member], name: str) -> tuple[Member, ...]:
    first = (name.casefold(), *_FIRST_SHEETS)

    def place(member: Member) -> tuple[object, ...]:
        sheet = member.sheet.casefold()
        return (
            first.index(sheet) if sheet in first else len(first),
            order_of(sheet),
            -1 if member.variant is None else member.variant,
            # Ohne Ebene ist es das Ding selbst, wie `color`.
            LAYERS.index(member.layer) if member.layer else 0,
            member.file.path,
        )

    return tuple(sorted(members, key=place))


def _description(file: File, beside: Iterable[File]) -> File | None:
    """`gun_works_work.json` für `gun_works_work_color.png`, auch wenn es `gun_works.json` gibt."""
    stem = file.stem.casefold()
    matching = [each for each in beside if f"{stem}_".startswith(f"{each.stem.casefold()}_")]
    return max(matching, key=lambda each: len(each.stem), default=None)


def _of_the_folder(folder: str, files: Sequence[File], beside: Sequence[File]) -> File | None:
    """Die JSON, die alle Bilder des Ordners meint: Sie heißt wie er, oder sie ist die einzige und
    passt zu keinem einzelnen."""
    name = PurePosixPath(folder).name.casefold()
    for each in beside:
        if each.stem.casefold() == name:
            return each
    if len(beside) != 1 or any(_description(file, beside) for file in files):
        return None
    return beside[0]


def _related(entries: Sequence[Entry]) -> list[Entry]:
    """In einem Ordner: Wer mit dem ganzen Namen eines anderen beginnt, steht bei ihm."""
    by_name: Mapping[tuple[bool, tuple[object, ...]], Entry] = {
        (entry.kind is Kind.SOUND, order_of(entry.name)): entry for entry in entries
    }
    pictures = {entry.name.casefold(): entry for entry in entries if entry.kind in _PICTURES}
    found: list[Entry] = []
    for entry in entries:
        rest = None
        if entry.description and entry.name.casefold().endswith(_WORK):
            rest = pictures.get(entry.name.casefold().removesuffix(_WORK))
        name = order_of(entry.name)
        # Der kürzeste zuerst: Alle stehen bei demselben, nicht in einer Kette.
        shorter = (
            by_name.get((entry.kind is Kind.SOUND, name[:length])) for length in range(1, len(name))
        )
        home = next((each for each in shorter if each), None)
        found.append(replace(entry, belongs_to=home and home.id, rest=rest))
    return found
