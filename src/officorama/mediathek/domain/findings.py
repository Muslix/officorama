"""Was in der Mediathek nicht gebraucht wird, doppelt ist oder fehlt (docs/spec.md, 3.11).

Hier wird nur gefunden. Löschen, verschieben und umbenennen darf das Büro nie: In Godot hängen an
jeder Datei `.import`, `.uid` und Verweise in Szenen.
"""

import json
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath
from statistics import median_low
from typing import cast

from officorama.mediathek.domain.bundles import LAYERS, Entry
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import File, Kind, identifier, is_below, kind_of
from officorama.mediathek.domain.mentions import Mentions
from officorama.mediathek.domain.order import Order

TIMES = 4
LARGE_FROM = 65_536
FEWEST = 5
"""Auffällig groß ist, was viermal so groß ist wie üblich und mindestens 64 KB. Was üblich ist,
sagen erst fünf Dateien."""


class Reason(StrEnum):
    UNUSED = "unbenutzt"
    TWICE = "doppelt"
    LARGE = "gross"
    INCOMPLETE = "unvollstaendig"
    UNCREDITED = "ohne_herkunft"


@dataclass(frozen=True, slots=True)
class Finding:
    reason: Reason
    name: str
    paths: tuple[str, ...] = ()
    """Die Dateien, um die es geht."""
    same: tuple[tuple[str, ...], ...] = ()
    """Nur bei `TWICE`: `paths`, geteilt nach Inhalt. Aus jeder Gruppe muss eine Datei bleiben."""
    entry: str | None = None
    """Kennung des Eintrags, der dazu etwas zeigt."""
    size: int = 0
    usual: int = 0
    """Nur bei `LARGE`: wie groß Dateien dort sonst sind."""
    missing: tuple[str, ...] = ()
    """Nur bei `INCOMPLETE`: was es nicht gibt."""
    named_in: tuple[str, ...] = ()
    """Wer das Fehlende nennt."""

    @property
    def key(self) -> str:
        """So steht er in den Einstellungen, wenn der Nutzer sagt, er sei in Ordnung. Bei
        Fehlendem ist es das Fehlende: Wer es noch alles nennt, ändert daran nichts."""
        about = self.missing if self.missing else self.paths
        return f"{self.reason}:{'|'.join(sorted(about))}"

    @property
    def id(self) -> str:
        return finding_id(self.key)


def finding_id(key: str) -> str:
    return identifier(f"befund:{key}")


@dataclass(frozen=True, slots=True)
class Survey:
    findings: tuple[Finding, ...]
    has_code: bool
    """Ohne Code lässt sich nicht sagen, was unbenutzt ist."""
    complete: bool
    """`False`, wenn es mehr Text gibt, als das Büro liest."""


def names_of(entry: Entry) -> frozenset[str]:
    """Wie jemand das Ding nennt. Ein Bogen heißt oft nur `walk`: Das meint kein bestimmtes."""
    stems = {member.file.stem for member in entry.members}
    if entry.description:
        whole = entry.name.casefold()
        stems = {stem for stem in stems if stem.casefold().startswith(whole)}
        names = {entry.name, entry.description.stem, *stems}
    else:
        names = {entry.name, *stems}
    # `explosion/1.png`: Eine Zahl sagt nichts, der Ordner schon.
    folder = PurePosixPath(entry.folder).name
    return frozenset(folder if name.isdecimal() and folder else name for name in names)


def unused(entries: Sequence[Entry], mentions: Mentions, order: Order) -> Iterator[Finding]:
    """Aus einem dazugenommenen Ordner nichts: Was das Projekt nicht kennt, nennt es auch nicht.
    Auch Vorschaubögen neben einem Sprite nicht: Die sind für Menschen da, kein Code lädt sie."""
    sprites = {entry.folder for entry in entries if entry.description}
    for entry in entries:
        if any(is_below(entry.folder, folder) for folder in order.added):
            continue
        if entry.is_preview and entry.folder in sprites:
            continue
        own = entry.description and entry.description.path
        if not any(mentions.knows(name, own) for name in names_of(entry)):
            paths = _paths(entry.files)
            yield Finding(Reason.UNUSED, entry.name, paths, entry=entry.id, size=entry.size)


def same_size(entries: Iterable[Entry]) -> Sequence[File]:
    """Nur sie können gleich sein. Schatten, Leuchten und Teamfarbe zählen nicht: Ein Sprite braucht
    sie unter seinem Namen, auch wenn sie leer sind."""
    by_size: dict[int, list[File]] = defaultdict(list)
    for entry in entries:
        for member in entry.members:
            if member.file.size and member.layer in (None, LAYERS[0]):
                by_size[member.file.size].append(member.file)
    return [file for files in by_size.values() if len(files) > 1 for file in files]


def twice(entries: Iterable[Entry], content: Mapping[str, str]) -> Iterator[Finding]:
    """`content` sagt je Pfad, was darin steht. Eine Kopie eines ganzen Sprites ist ein Befund."""
    homes: dict[str, Entry] = {}
    same: dict[str, list[File]] = defaultdict(list)
    for entry in entries:
        for member in entry.members:
            if member.file.path in content:
                homes[member.file.path] = entry
                same[content[member.file.path]].append(member.file)
    together: dict[tuple[str, ...], list[list[File]]] = defaultdict(list)
    for files in same.values():
        if len(files) > 1:
            between = tuple(sorted({homes[file.path].id for file in files}))
            together[between].append(files)
    for groups in together.values():
        files = [file for group in groups for file in group]
        entry = homes[files[0].path]
        spare = sum(group[0].size * (len(group) - 1) for group in groups)
        split = tuple(_paths(group) for group in groups)
        yield Finding(Reason.TWICE, entry.name, _paths(files), split, entry.id, spare)


def large(library: Library) -> Iterator[Finding]:
    """Verglichen wird Gleiches: Ein Schatten ist immer kleiner als das Bild dazu."""
    for shelf in library.shelves:
        peers: dict[tuple[Kind | None, str], list[tuple[Entry, File]]] = defaultdict(list)
        for entry in shelf.entries:
            for member in entry.members:
                kind = kind_of(member.file.path)
                peers[kind, member.layer or LAYERS[0]].append((entry, member.file))
        found: dict[str, list[tuple[File, int]]] = defaultdict(list)
        for each in peers.values():
            usual = median_low(file.size for _, file in each)
            for entry, file in each if len(each) >= FEWEST else ():
                if file.size >= max(LARGE_FROM, TIMES * usual):
                    found[entry.id].append((file, usual))
        for entry in shelf.entries:
            if not (those := found.get(entry.id)):
                continue
            files = [file for file, _ in those]
            size, usual = max((file.size, usual) for file, usual in those)
            paths = _paths(files)
            yield Finding(Reason.LARGE, entry.name, paths, entry=entry.id, size=size, usual=usual)


def without_layer(entry: Entry, description: str | None) -> Finding | None:
    """`description` ist der Inhalt der JSON eines Sprites."""
    lost = _announced(entry, description) if description is not None else None
    if lost is None:
        lost = _without_picture(entry)
    if not lost:
        return None
    named = (entry.description.path,) if entry.description else ()
    missing = tuple(f"{entry.folder}/{name}" if entry.folder else name for name in lost)
    paths = _paths(member.file for member in entry.members)
    return Finding(
        Reason.INCOMPLETE, entry.name, paths, entry=entry.id, missing=missing, named_in=named
    )


def _without_picture(entry: Entry) -> Sequence[str]:
    """Ein Schatten ohne das Ding, das ihn wirft."""
    layers: dict[tuple[str, int | None], set[str]] = defaultdict(set)
    for member in entry.members:
        layers[member.sheet, member.variant].add(member.layer or LAYERS[0])
    suffix = PurePosixPath(entry.members[0].file.path).suffix
    return [
        f"{sheet}{'' if variant is None else f'_{variant}'}_{LAYERS[0]}{suffix}"
        for (sheet, variant), there in layers.items()
        if LAYERS[0] not in there
    ]


def _announced(entry: Entry, description: str) -> Sequence[str] | None:
    """Was die JSON unter `passes` verspricht und nicht da ist. `None`, wenn sie dazu nichts sagt
    oder ihre Bögen anders heißen, als wir sie kennen."""
    try:
        raw: object = json.loads(description)
    except ValueError, RecursionError:
        return None
    top = _table(raw)
    sheets = _table(top.get("sheets"))
    stems = {member.file.stem.casefold() for member in entry.members}
    suffix = PurePosixPath(entry.members[0].file.path).suffix
    whole, understood = entry.name.casefold(), False
    lost, apart = list[tuple[str | None, str, str]](), False
    for name, about in sheets.items():
        passes = _table(about).get("passes", top.get("passes"))
        listed = cast("list[object]", passes) if isinstance(passes, list) else []
        layers = [layer for layer in LAYERS if layer in listed]
        sheet = name.casefold()
        bases = [sheet, f"{whole}_{sheet}"]
        if len(sheets) == 1 or sheet == "idle" or whole.endswith(f"_{sheet}"):
            bases.append(whole)
        there = {base: _layers_of(base, stems) for base in bases}
        base = next((base for base in bases if there[base]), None)
        understood |= bool(base and layers)
        # Heißt ein Bogen nach dem Sprite, liegen in dem Ordner mehrere Dinge, und alle heißen so.
        apart |= base not in {None, sheet}
        missing = [layer for layer in layers if not base or layer not in there[base]]
        lost += [(base, sheet, layer) for layer in missing]
    if not understood:
        return None
    before = f"{whole}_" if apart else ""
    return [f"{base or before + sheet}_{layer}{suffix}" for base, sheet, layer in lost]


def _layers_of(base: str, stems: set[str]) -> set[str]:
    found = {layer for layer in LAYERS if f"{base}_{layer}" in stems}
    return found | ({LAYERS[0]} if base in stems else set())


def _table(raw: object) -> dict[str, object]:
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def nowhere(named: Mapping[str, Iterable[str]], known: Iterable[Finding]) -> Iterator[Finding]:
    """`named` sagt je Datei, die es nicht gibt, wer sie nennt. Was `known` schon sagt, fehlt."""
    said = {path.casefold() for finding in known for path in finding.missing}
    for path, those in named.items():
        by = tuple(sorted(those))
        beside = {f"{each.rpartition('/')[0]}/{path}".lstrip("/").casefold() for each in by}
        if not said.intersection({path.casefold(), *beside}):
            name = PurePosixPath(path).name
            yield Finding(Reason.INCOMPLETE, name, missing=(path,), named_in=by)


def uncredited(library: Library, credited: frozenset[str]) -> Iterator[Finding]:
    """Ob etwas fremd ist, sagt keine Datei. Steht aus ihrem Ordner anderes derselben Art in
    `CREDITS.md`, ist sie es vermutlich auch; Selbstgemachtes steht dort nirgends."""
    foreign: set[tuple[str, Kind | None]] = set()
    for path in credited:
        foreign.add((path.rpartition("/")[0], kind_of(path)))
    for entry in library.entries.values():
        files = [
            member.file
            for member in entry.members
            if (entry.folder, kind_of(member.file.path)) in foreign
        ]
        if files and not any(file.path in credited for file in files):
            paths = _paths(files)
            yield Finding(Reason.UNCREDITED, entry.name, paths, entry=entry.id, size=entry.size)


def sorted_findings(findings: Iterable[Finding]) -> tuple[Finding, ...]:
    """Nach Art, und je Art zuerst, was am meisten Platz braucht."""
    reasons = list(Reason)

    def place(each: Finding) -> tuple[int, int, str, str]:
        return reasons.index(each.reason), -each.size, each.name.casefold(), each.key

    return tuple(sorted(findings, key=place))


def _paths(files: Iterable[File]) -> tuple[str, ...]:
    return tuple(file.path for file in files)
