"""Wie ein Sprite aus seinen Bögen entsteht (docs/spec.md, 3.11, und docs/adr/0054).

Eine JSON sagt, wie viele Bilder ein Bogen hat, wo sie liegen und was Zeilen und Spalten bedeuten.
Hier wird daraus für jeden Bogen dieselbe einfache Form: je Bild seine Ausschnitte und je Achse, um
wie viel ihre Werte weiterzählen. Wer sie zeichnet, muss kein Packverfahren kennen.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import product
from typing import cast

from officorama.mediathek.domain.bundles import LAYERS, Entry
from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.json_values import (
    Pair,
    count_in,
    numbers_in,
    pair,
    table,
    word,
)
from officorama.mediathek.domain.media import File
from officorama.mediathek.domain.scenes import Scenes, UnclearScenesError, scenes_of

LARGEST_DESCRIPTION = 8_000_000
"""Bytes. Die Arbeitsszenen der Gebäude sind die größten und haben unter einem Megabyte."""
FRAME = "frame"
"""Diese Achse ist die Zeit. Jede andere stellt der Nutzer ein."""
DEFAULT_FPS = 10.0

_MOST_CELLS = 50_000
_LARGEST_CELL = 4096
_FASTEST = 240.0
_SCENES = ("pieces", "clips", "stages")
"""Daran erkennt man die Szenen der Gebäude."""
_WORK, _BUILD, _STATE = "work", "build", "state"
_STAGE = "stage"
"""Auf dieser Achse wächst etwas. Am Anfang ist davon oft noch nichts zu sehen."""
_ONCE = ("die", "fire")
"""Läuft auch ohne `loop: false` nur einmal."""
_IDLE = "idle"
_BASES = ("body", _IDLE)
_TERM = re.compile(r"\s*([^\W\d]\w*)\s*(?:\*\s*(\d{1,6}))?\s*")

type Cell = tuple[int, int, int, int, int, int]
"""`x, y, w, h` im Bogen und `ox, oy` in der gedachten Zelle."""
type Picture = tuple[Cell, ...]
"""Die Ausschnitte eines Bildes. Leer, wo nichts zu zeichnen ist."""


class Flaw(StrEnum):
    UNREADABLE = "unlesbar"
    NO_SHEETS = "ohne_boegen"
    SCENES = "szenen"
    UNCLEAR = "unklar"
    NO_PICTURE = "ohne_bild"
    MISMATCH = "passt_nicht"


@dataclass(frozen=True, slots=True)
class Trouble:
    flaw: Flaw
    file: str = ""
    """Um welche Datei es geht."""
    wanted: Pair = (0, 0)
    actual: Pair = (0, 0)


@dataclass(frozen=True, slots=True)
class Axis:
    name: str
    offsets: tuple[int, ...]
    """Je Wert, um wie viel er im Bogen weiterzählt. Die Nummer eines Bildes ist die Summe über
    alle Achsen."""


@dataclass(frozen=True, slots=True)
class Flow:
    """Der Ablauf einer Bewegung, mindestens zwei Bilder."""

    offsets: tuple[int, ...]
    fps: float
    loop: bool


@dataclass(frozen=True, slots=True)
class Sheet:
    name: str
    layers: Mapping[str, File] = field(default_factory=dict[str, File])
    cell: Pair = (0, 0)
    pivot: Pair = (0, 0)
    """Der Fußpunkt in der Zelle. Er bleibt über alle Bilder und Bögen an derselben Stelle."""
    axes: tuple[Axis, ...] = ()
    flow: Flow | None = None
    pictures: tuple[Picture, ...] = ()
    trouble: Trouble | None = None
    """Warum sich dieser Bogen nicht zusammensetzen lässt."""
    scenes: Scenes | None = None
    """Ihre Nummern zählen im `flow`."""
    states: Sheet | None = None
    """Was in einem Abschnitt der Arbeit schon fest steht: je Spalte ein Bild im `flow`."""
    on_top: bool = False
    """Liegt über dem ruhenden Gebäude, auch wenn es selbst einen Schatten wirft."""


@dataclass(frozen=True, slots=True)
class Piece:
    """Ein Ausschnitt aus einer Ebene und wo er im zusammengesetzten Bild liegt."""

    file: File
    layer: str
    box: tuple[int, int, int, int]
    """Links, oben, rechts, unten im Bogen."""
    at: Pair


@dataclass(frozen=True, slots=True)
class Still:
    size: Pair
    pieces: tuple[Piece, ...]


@dataclass(frozen=True, slots=True)
class Sprite:
    sheets: tuple[Sheet, ...] = ()
    """Was still steht, zuerst, das Unterste vorn. Dann die Bewegungen, die in Schleife vorn."""
    trouble: Trouble | None = None
    """Gesetzt, wenn sich gar nichts zusammensetzen lässt."""
    rest: Entry | None = None
    """Das ruhende Gebäude. Aus seinen Dateien können Bögen stammen."""
    without_rest: bool = False
    """Es gibt eines, aber es ließ sich nicht darunterlegen."""


@dataclass(frozen=True, slots=True)
class Rest:
    """Das ruhende Gebäude, über dem eine Arbeit läuft."""

    entry: Entry
    sprite: Sprite | None
    """`None`, wenn es keine JSON hat."""


def composed(
    data: bytes, entry: Entry, measures: Mapping[str, Measure], rest: Rest | None = None
) -> Sprite:
    """`data` ist der Inhalt der JSON, `measures` je Kennung die Maße der Bilder. Wirft nie."""
    try:
        raw: object = json.loads(data)
    except ValueError, RecursionError:
        return Sprite(trouble=Trouble(Flaw.UNREADABLE))
    top = table(raw)
    named = table(top.get("sheets"))
    if not named:
        return Sprite(trouble=Trouble(Flaw.NO_SHEETS))
    sheets = [
        _sheet(name, top | table(rows), _files(name, entry, len(named) == 1, rest), measures)
        for name, rows in named.items()
    ]
    sheets = _with_states(sheets, rest)
    useful = [sheet for sheet in sheets if not sheet.trouble]
    ordered = sorted(sheets, key=lambda sheet: _place(sheet, _base(useful, entry)))
    made = Sprite(tuple(ordered), rest=rest and rest.entry)
    if not useful:
        return replace(made, trouble=sheets[0].trouble)
    if rest is None or any(sheet.name.casefold() in _BASES for sheet in useful):
        return made
    return _over(made, rest, measures)


def _with_states(sheets: Sequence[Sheet], rest: Rest | None) -> list[Sheet]:
    """`state` ist nichts für sich, es gehört zu den Szenen und folgt ihnen."""
    if not any(sheet.scenes for sheet in sheets):
        return list(sheets)
    there = [*sheets, *(rest.sprite.sheets if rest and rest.sprite else ())]
    states = next(
        (each for each in there if each.name.casefold() == _STATE and not each.trouble), None
    )
    if states is None:
        return list(sheets)
    # Seine Spalten sind keine Zeit und kein Regler: Welche gilt, sagt der Teil, der läuft.
    columns = Flow(tuple(range(len(states.pictures))), DEFAULT_FPS, loop=False)
    states = replace(states, axes=(), flow=columns)
    return [
        replace(sheet, states=states) if sheet.scenes else sheet
        for sheet in sheets
        if sheet.name.casefold() != _STATE
    ]


def _over(work: Sprite, rest: Rest, measures: Mapping[str, Measure]) -> Sprite:
    base = _resting(work, rest, measures)
    if base is None:
        return replace(work, without_rest=True)
    sheets = (replace(each, on_top=True) if each.flow else each for each in work.sheets)
    return replace(work, sheets=(replace(base, name=_IDLE), *sheets))


def _resting(work: Sprite, rest: Rest, measures: Mapping[str, Measure]) -> Sheet | None:
    if rest.sprite:
        base = next((sheet for sheet in rest.sprite.sheets if not sheet.trouble), None)
        # Bewegt es sich auch in Ruhe, steht es unter der Arbeit still.
        return base and replace(base, flow=None, scenes=None, states=None)
    files = {
        member.layer or LAYERS[0]: member.file
        for member in reversed(rest.entry.members)
        if member.variant is None
    }
    # Ohne JSON kennt es niemand genau. Ist es so groß wie eine Zelle der Arbeit, ist es eine.
    like = next(sheet for sheet in work.sheets if not sheet.trouble)
    sizes = [measures.get(file.id, Measure()) for file in files.values()]
    if not files or any((size.width, size.height) != like.cell for size in sizes):
        return None
    return Sheet(_IDLE, files, like.cell, like.pivot, pictures=(((0, 0, *like.cell, 0, 0),),))


def still(sprite: Sprite) -> Still:
    """Ein Bild, an dem man das Ding erkennt. Nur für ein Sprite ohne `trouble`."""
    sheets = [sheet for sheet in sprite.sheets if not sheet.trouble]
    parts = [sheet for sheet in sheets if not sheet.flow]
    moving = [sheet for sheet in sheets if sheet.flow][:1]
    # So groß wie das, was die Kachel unter der Maus abspielt: Sonst spränge es dort.
    around = [each for sheet in (*parts, *moving) for each in (sheet, sheet.states) if each]
    left, top = (max(sheet.pivot[axis] for sheet in around) for axis in (0, 1))
    right, bottom = (
        max(sheet.cell[axis] - sheet.pivot[axis] for sheet in around) for axis in (0, 1)
    )
    # Das ruhende Gebäude allein sähe man auch auf seiner eigenen Kachel.
    shown = [*parts, *(sheet for sheet in moving if sheet.on_top or not parts)]
    pieces: list[tuple[int, Piece]] = []
    for sheet, picture in (told for each in shown for told in _telling(each)):
        for layer, file in sheet.layers.items():
            # Bei Tag leuchtet nichts, außer es gibt sonst nichts zu sehen.
            if layer == "glow" and "color" in sheet.layers:
                continue
            for x, y, width, height, across, down in picture:
                at = (left - sheet.pivot[0] + across, top - sheet.pivot[1] + down)
                piece = Piece(file, layer, (x, y, x + width, y + height), at)
                pieces.append((0 if layer == "shadow" else 1, piece))
    pieces.sort(key=lambda each: each[0])
    return Still((left + right, top + bottom), tuple(piece for _, piece in pieces))


def _telling(sheet: Sheet) -> Iterable[tuple[Sheet, Picture]]:
    """Was einmal abläuft, etwa eine Explosion, zeigt in der Mitte am meisten, ein Bau auch."""
    if not sheet.flow:
        halves = (axis.offsets for axis in sheet.axes if axis.name == _STAGE)
        yield sheet, sheet.pictures[sum(each[len(each) // 2] for each in halves)]
        return
    offsets, middle = sheet.flow.offsets, not sheet.flow.loop
    if sheet.scenes:
        # Am Ende der Arbeit ist am meisten zu sehen.
        stages = [stage.parts for stage in sheet.scenes.stages if stage.parts]
        part = (stages[-1] if stages else sheet.scenes.parts)[-1]
        offsets, middle = offsets[part.start : part.start + part.frames], True
        if sheet.states and part.state is not None and part.state < len(sheet.states.pictures):
            yield sheet.states, sheet.states.pictures[part.state]
    first = len(offsets) // 2 if middle else 0
    pictures = (sheet.pictures[offset] for offset in (*offsets[first:], *offsets[:first]))
    yield sheet, next((picture for picture in pictures if picture), ())


def _base(sheets: Iterable[Sheet], entry: Entry) -> str | None:
    """Der Bogen, der ganz unten liegt: der Rumpf, darüber Turm und Ladung."""
    names = [sheet.name for sheet in sheets if not sheet.flow]
    wanted = (*_BASES, entry.name.casefold())
    by_name = {name.casefold(): name for name in names}
    return next((by_name[name] for name in wanted if name in by_name), names[0] if names else None)


def _place(sheet: Sheet, base: str | None) -> tuple[bool, ...]:
    moves = sheet.flow is not None
    once = sheet.flow is not None and not sheet.flow.loop
    # Zuerst die Arbeit, um die es geht, dann etwa das Entladen.
    aside = moves and not sheet.on_top
    return sheet.name != base, moves or sheet.trouble is not None, aside, once


def _files(name: str, entry: Entry, only: bool, rest: Rest | None) -> Mapping[str, File]:
    """`halle_state_color.png` heißt nach dem Gebäude, auch wenn `halle_work.json` es nennt."""
    found = _pictures(name, entry, only)
    return found or (_pictures(name, rest.entry, only=False) if rest else {})


def _pictures(name: str, entry: Entry, only: bool) -> Mapping[str, File]:
    """Je Ebene ihre Datei. `walk_color.png` für `walk`; liegen mehrere Dinge in einem Ordner,
    steht ihr Name davor oder, beim ruhenden oder einzigen Bogen, allein."""
    sheet, whole = name.casefold(), entry.name.casefold()
    bases = [sheet, f"{whole}_{sheet}"]
    if only or sheet == _IDLE or whole.endswith(f"_{sheet}"):
        bases.append(whole)
    by_stem = {member.file.stem.casefold(): member.file for member in entry.members}
    for base in bases:
        found = {layer: by_stem.get(f"{base}_{layer}") for layer in LAYERS}
        found["color"] = found["color"] or by_stem.get(base)
        if any(found.values()):
            return {layer: file for layer, file in found.items() if file}
    return {}


def _sheet(
    name: str, raw: Mapping[str, object], files: Mapping[str, File], measures: Mapping[str, Measure]
) -> Sheet:
    def refused(flaw: Flaw, file: str = "", wanted: Pair = (0, 0), actual: Pair = (0, 0)) -> Sheet:
        return Sheet(name, files, trouble=Trouble(flaw, file, wanted, actual))

    passes = raw.get("passes")
    if isinstance(passes, list):
        listed = {str(each).casefold() for each in cast("list[object]", passes)}
        if "color" in listed and "color" not in files:
            return refused(Flaw.NO_PICTURE, f"{name}_color.png")
        files = {layer: file for layer, file in files.items() if layer in listed}
    if not files:
        return refused(Flaw.NO_PICTURE, f"{name}_color.png")
    laid = _laid(raw)
    if laid is None:
        return refused(Flaw.UNCLEAR)
    for file in files.values():
        measure = measures.get(file.id, Measure())
        if not measure.width or not measure.height:
            return refused(Flaw.NO_PICTURE, file.name)
        actual = (measure.width, measure.height)
        if not laid.fits(actual):
            return refused(Flaw.MISMATCH, file.name, laid.size, actual)
    axes, flow, pictures = _timed(name, raw, laid)
    try:
        scenes = scenes_of(raw, len(flow.offsets))
    except UnclearScenesError:
        return refused(Flaw.SCENES)
    kind = name.casefold()
    return Sheet(
        name,
        files,
        laid.cell,
        laid.pivot,
        axes,
        flow if scenes or len(flow.offsets) > 1 else None,
        pictures,
        scenes=scenes,
        on_top=kind != _BUILD and (kind == _WORK or _is_scene(raw)),
    )


def _is_scene(raw: Mapping[str, object]) -> bool:
    return any(raw.get(key) for key in _SCENES)


@dataclass(frozen=True, slots=True)
class _Laid:
    """Wo die Bilder liegen."""

    cell: Pair
    pivot: Pair
    rows: int
    cols: int
    meanings: tuple[str, str]
    pictures: tuple[Picture, ...]
    size: Pair
    """So groß ist der Bogen, dicht gepackt mindestens."""
    packed: bool

    def fits(self, actual: Pair) -> bool:
        if self.packed:
            return actual[0] >= self.size[0] and actual[1] >= self.size[1]
        return actual == self.size


def _laid(raw: Mapping[str, object]) -> _Laid | None:
    cell, pivot = pair(raw.get("cell_size")), pair(raw.get("pivot", [0, 0]))
    pieces = raw.get("pieces") or None
    packed = raw.get("rects") if pieces is None else pieces
    rows, cols = count_in(raw.get("rows", 1)), count_in(raw.get("cols", 1))
    # Eine Szene ist immer ein Ablauf, auch wenn es niemand dazuschreibt.
    row, col = (FRAME, FRAME) if _is_scene(raw) else ("row", "col")
    meanings = (word(raw.get("row_meaning"), row), word(raw.get("col_meaning"), col))
    if isinstance(packed, list) and "rows" not in raw and "cols" not in raw:
        # Nur Ausschnitte und sonst nichts: Das ist ein Ablauf.
        cols, meanings = count_in(len(cast("list[object]", packed))), ("row", FRAME)
    if not cell or not pivot or not rows or not cols or rows * cols > _MOST_CELLS:
        return None
    if not all(0 < edge <= _LARGEST_CELL for edge in cell):
        return None
    if any(abs(value) > 2 * _LARGEST_CELL for value in pivot):
        return None
    if packed is None:
        wrap = count_in(raw.get("wrap_rows") or rows)
        if not wrap:
            return None
        pictures, size = _grid(rows, cols, cell, wrap)
    else:
        found = _packed(cast("object", packed), rows * cols, in_pieces=pieces is not None)
        if found is None:
            return None
        pictures, size = found
    return _Laid(cell, pivot, rows, cols, meanings, pictures, size, packed=packed is not None)


def _grid(rows: int, cols: int, cell: Pair, wrap: int) -> tuple[tuple[Picture, ...], Pair]:
    """Nach `wrap` Zeilen beginnt rechts daneben ein neuer Block mit ebenso vielen Spalten."""
    width, height = cell
    pictures: list[Picture] = []
    for row, col in product(range(rows), range(cols)):
        block, line = divmod(row, wrap)
        pictures.append((((block * cols + col) * width, line * height, width, height, 0, 0),))
    blocks = -(-rows // wrap)
    return tuple(pictures), (blocks * cols * width, min(rows, wrap) * height)


def _packed(raw: object, count: int, *, in_pieces: bool) -> tuple[tuple[Picture, ...], Pair] | None:
    """`rects` nennt je Bild einen Ausschnitt, `pieces` eine Liste davon."""
    if not isinstance(raw, list):
        return None
    pictures: list[Picture] = []
    for each in cast("list[object]", raw)[:count]:
        if in_pieces and each and not isinstance(each, list):
            return None
        rects = cast("list[object]", (each or []) if in_pieces else [each])
        cells = [_cell(rect) for rect in rects if rect]
        if None in cells:
            return None
        # Ein Ausschnitt ohne Fläche ist keiner.
        pictures.append(tuple(cell for cell in cells if cell and cell[2] and cell[3]))
    pictures += [()] * (count - len(pictures))
    there = [cell for picture in pictures for cell in picture]
    wide = max((x + w for x, _, w, *_ in there), default=0)
    high = max((y + h for _, y, _, h, *_ in there), default=0)
    return tuple(pictures), (wide, high)


def _cell(raw: object) -> Cell | None:
    numbers = numbers_in(raw)
    if numbers is None or len(numbers) != 6 or min(numbers[:4]) < 0:
        return None
    x, y, width, height, across, down = numbers
    return x, y, width, height, across, down


def _timed(
    name: str, raw: Mapping[str, object], laid: _Laid
) -> tuple[tuple[Axis, ...], Flow, tuple[Picture, ...]]:
    """Was in beiden Achsen gleich heißt, ist eine: `frame` und `frame` ein langer Ablauf."""
    steps: dict[str, list[Pair]] = {}
    for meaning, size, step in (
        (laid.meanings[0], laid.rows, laid.cols),
        (laid.meanings[1], laid.cols, 1),
    ):
        for axis, count, each in _terms(meaning, size):
            if count > 1:
                steps.setdefault(axis, []).append((count, each * step))
    axes = {
        axis: tuple(
            sum(chosen)
            for chosen in product(*(range(0, count * step, step) for count, step in parts))
        )
        for axis, parts in steps.items()
    }
    offsets, pictures = axes.pop(FRAME, (0,)), laid.pictures
    # Ein Wert, zu dem es kein Bild gibt, etwa im letzten, halb vollen Achtel.
    there = len(pictures)
    axes = {axis: tuple(each for each in many if each < there) for axis, many in axes.items()}
    if frames := count_in(raw.get("frames", 0)):
        if frames <= len(offsets):
            offsets = offsets[:frames]
        else:
            pictures = (*pictures[:frames], *([()] * (there - frames)))
    fps, loop = raw.get("fps"), raw.get("loop")
    if not isinstance(fps, (int, float)) or isinstance(fps, bool) or not 0 < fps <= _FASTEST:
        fps = DEFAULT_FPS
    flow = Flow(
        offsets,
        float(fps),
        loop if isinstance(loop, bool) else name.casefold() not in _ONCE,
    )
    return (
        tuple(Axis(axis, many) for axis, many in axes.items()),
        flow,
        pictures,
    )


def _terms(meaning: str, size: int) -> Sequence[tuple[str, int, int]]:
    """`variant*8+direction` sind zwei Achsen, je mit Zahl der Werte und Schrittweite. Was sich so
    nicht lesen lässt, ist eine mit dem ganzen Text als Namen."""
    found = [_TERM.fullmatch(part) for part in meaning.split("+")]
    terms = sorted(((int(each[2] or 1), each[1]) for each in found if each), reverse=True)
    steps = [step for step, _ in terms]
    whole = [(meaning, size, 1)]
    if len(terms) != len(found) or steps[-1] != 1 or len(set(steps)) != len(steps):
        return whole
    before = [size, *steps[:-1]]
    if any(above % step for above, step in zip(before[1:], steps[1:], strict=True)):
        return whole
    return [
        (name, -(-above // step), step) for above, (step, name) in zip(before, terms, strict=True)
    ]
