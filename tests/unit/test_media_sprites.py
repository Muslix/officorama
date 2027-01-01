"""Was die JSON eines Sprites sagt: Achsen, Ablauf und wo jedes Bild liegt, auch wenn sie kaputt
ist. Die Beispiele folgen dem Format aus Spec 3.11."""

import json
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from PIL import Image

from officorama.mediathek.adapters import pillow_previews
from officorama.mediathek.adapters.pillow_previews import EDGE, TEAM, PillowPreviews
from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.media import File
from officorama.mediathek.domain.refusals import GoneError, NoPreviewError
from officorama.mediathek.domain.sprites import (
    DEFAULT_FPS,
    Axis,
    Flaw,
    Flow,
    Piece,
    Sheet,
    Sprite,
    Still,
    Trouble,
    composed,
    still,
)
from tests.unit.media import file, library

FOLDER = "assets/units/ding"
type Size = tuple[int, int]
type Raw = dict[str, Any]
WALK = {
    "rows": 16,
    "cols": 8,
    "row_meaning": "direction",
    "col_meaning": "frame",
    "fps": 17,
    "passes": ["color", "shadow", "team"],
}


def sprite(description: object, **sizes: Size) -> Sprite:
    """`sizes` nennt je Datei ohne Endung, wie groß sie ist; `(0, 0)` heißt beschädigt."""
    paths = [f"{FOLDER}/{stem}.png" for stem in sizes]
    [entry] = library(*paths, json=[f"{FOLDER}/ding.json"]).entries.values()
    data = description if isinstance(description, bytes) else json.dumps(description).encode()
    return composed(data, entry, measured(entry, sizes))


def measured(entry: Entry, sizes: dict[str, Size]) -> dict[str, Measure]:
    return {
        member.file.id: Measure(*(edge or None for edge in sizes[member.file.stem]))
        for member in entry.members
    }


def one(sheet: Raw, size: Size, name: str = "main") -> Sheet:
    """Ein einziger Bogen mit Zellen von 10 × 20 Pixeln."""
    top = {"cell_size": [10, 20], "pivot": [5, 18], "sheets": {name: sheet}}
    [found] = sprite(top, **{f"{name}_color": size}).sheets
    return found


def test_the_example_of_the_spec() -> None:
    size = (8 * 196, 16 * 184)
    found = sprite(
        {"cell_size": [196, 184], "pivot": [80, 124], "sheets": {"walk": WALK}},
        walk_color=size,
        walk_shadow=size,
        walk_team=size,
        walk_glow=(1, 1),
    )
    assert found.trouble is None
    [walk] = found.sheets
    # `glow` steht nicht unter `passes`, gehört also nicht dazu.
    assert {layer: each.name for layer, each in walk.layers.items()} == {
        "color": "walk_color.png",
        "shadow": "walk_shadow.png",
        "team": "walk_team.png",
    }
    assert (walk.cell, walk.pivot) == ((196, 184), (80, 124))
    assert walk.axes == (Axis("direction", tuple(range(0, 128, 8))),)
    assert walk.flow == Flow(tuple(range(8)), 17.0, loop=True)
    assert walk.flow
    # Bild Nummer = Zeile × cols + Spalte: Richtung 3, Bild 5.
    assert walk.pictures[walk.axes[0].offsets[3] + walk.flow.offsets[5]] == (
        (5 * 196, 3 * 184, 196, 184, 0, 0),
    )


def test_every_sheet_may_have_its_own_cell_and_pivot() -> None:
    found = sprite(
        {
            "cell_size": [10, 20],
            "pivot": [5, 18],
            "sheets": {
                "die": {
                    "cell_size": [30, 20],
                    "pivot": [15, 18],
                    "cols": 2,
                    "col_meaning": "frame",
                },
                "walk": {"cols": 2, "col_meaning": "frame"},
                "idle": {},
            },
        },
        die_color=(60, 20),
        walk_color=(20, 20),
        idle_color=(10, 20),
    )
    # Was still steht, zuerst. `die` läuft auch ohne `loop` nur einmal und steht darum hinten.
    assert [sheet.name for sheet in found.sheets] == ["idle", "walk", "die"]
    idle, walk, die = found.sheets
    assert (idle.flow, idle.axes) == (None, ())
    assert walk.flow == Flow((0, 1), DEFAULT_FPS, loop=True)
    assert die.flow
    assert (die.flow.loop, die.cell, die.pivot) == (False, (30, 20), (15, 18))
    assert (walk.cell, walk.pivot) == ((10, 20), (5, 18))


def test_after_wrap_rows_a_new_block_begins_on_the_right() -> None:
    sheet = {"rows": 5, "cols": 2, "wrap_rows": 2, "row_meaning": "direction"}
    found = one(sheet, (60, 40))
    assert [cell[:2] for [cell] in found.pictures] == [
        *((0, 0), (10, 0), (0, 20), (10, 20)),
        *((20, 0), (30, 0), (20, 20), (30, 20)),
        *((40, 0), (50, 0)),
    ]


@given(rows=st.integers(1, 40), cols=st.integers(1, 12), wrap=st.integers(1, 45))
def test_no_two_pictures_share_a_place(rows: int, cols: int, wrap: int) -> None:
    blocks = -(-rows // wrap)
    size = (blocks * cols * 10, min(rows, wrap) * 20)
    found = one({"rows": rows, "cols": cols, "wrap_rows": wrap}, size)
    places = [cell[:2] for [cell] in found.pictures]
    assert len(set(places)) == len(places) == rows * cols
    assert all(x + 10 <= size[0] and y + 20 <= size[1] for x, y in places)


def test_packed_pictures_say_where_they_lie() -> None:
    rects = [[0, 0, 4, 5, 3, 9], [], [4, 0, 6, 7, 1, 2], None, [0, 0, 0, 0, 0, 0]]
    sheet = {"rows": 2, "cols": 3, "row_meaning": "frame", "col_meaning": "frame", "rects": rects}
    # Dicht gepackt darf der Bogen größer sein, als er müsste.
    found = one(sheet, (16, 16))
    assert found.pictures == (((0, 0, 4, 5, 3, 9),), (), ((4, 0, 6, 7, 1, 2),), (), (), ())
    assert found.flow
    assert found.flow.offsets == (0, 1, 2, 3, 4, 5)
    # Ohne Zeilen und Spalten ist es ein Ablauf.
    alone = one({"rects": rects[:3]}, (16, 16))
    assert alone.flow
    assert (alone.flow.offsets, alone.axes) == ((0, 1, 2), ())


@pytest.mark.parametrize(
    ("rows", "cols", "meanings", "axes", "flow"),
    [
        # Ein langer Ablauf, zeilenweise gezählt.
        (2, 3, ("frame", "frame"), {}, (0, 1, 2, 3, 4, 5)),
        # Zusammengesetzt: Zeile = Variante × 2 + Richtung.
        (
            *(4, 2, ("variant*2+direction", "frame")),
            {"variant": (0, 4), "direction": (0, 2)},
            (0, 1),
        ),
        (4, 1, ("direction + 2 * 1", "x"), {"direction + 2 * 1": (0, 1, 2, 3)}, None),
        (4, 1, ("direction+variant*2", "x"), {"variant": (0, 2), "direction": (0, 1)}, None),
        (3, 1, ("variant*2+direction", "x"), {"variant": (0, 2), "direction": (0, 1)}, None),
        (12, 1, ("a*6+b*2+c", "x"), {"a": (0, 6), "b": (0, 2, 4), "c": (0, 1)}, None),
        # Schrittweiten, die nicht aufgehen: lieber ein Regler als ein falsches Bild.
        (12, 1, ("a*6+b*4+c", "x"), {"a*6+b*4+c": tuple(range(12))}, None),
        (4, 1, ("a*2+b*2", "x"), {"a*2+b*2": (0, 1, 2, 3)}, None),
        # Dieselbe Bedeutung in beiden Achsen ist eine Achse.
        (2, 2, ("direction", "direction"), {"direction": (0, 1, 2, 3)}, None),
        # Unbekanntes und Fehlendes bekommt auch einen Regler, eine Achse mit einem Wert keinen.
        (3, 2, ("zauber", None), {"zauber": (0, 2, 4), "col": (0, 1)}, None),
        (1, 2, ("goods", 7), {"col": (0, 1)}, None),
    ],
)
def test_axes(
    rows: int,
    cols: int,
    meanings: tuple[object, object],
    axes: dict[str, tuple[int, ...]],
    flow: tuple[int, ...] | None,
) -> None:
    sheet = {"rows": rows, "cols": cols, "row_meaning": meanings[0], "col_meaning": meanings[1]}
    found = one(sheet, (cols * 10, rows * 20))
    assert {axis.name: axis.offsets for axis in found.axes} == axes
    assert (found.flow and found.flow.offsets) == flow


def test_a_sheet_that_is_not_full() -> None:
    both = {"rows": 2, "cols": 4, "row_meaning": "frame", "col_meaning": "frame", "frames": 5}
    flow = one(both, (40, 40)).flow
    assert flow
    assert flow.offsets == (0, 1, 2, 3, 4)
    # Je Richtung fehlen am Ende Bilder.
    rows = both | {"row_meaning": "direction", "frames": 3}
    found = one(rows, (40, 40))
    assert found.flow
    assert (found.flow.offsets, found.axes) == ((0, 1, 2), (Axis("direction", (0, 4)),))
    # Insgesamt gezählt: Der letzten Richtung fehlen zwei.
    found = one(rows | {"frames": 6}, (40, 40))
    assert found.flow
    assert found.flow.offsets == (0, 1, 2, 3)
    assert [not picture for picture in found.pictures] == [False] * 6 + [True] * 2
    # Nur eines davon ist da: Dann bewegt sich nichts.
    assert one(both | {"frames": 1}, (40, 40)).flow is None


@pytest.mark.parametrize(
    ("fps", "found"),
    [
        (17, 17.0),
        (7.5, 7.5),
        *((bad, DEFAULT_FPS) for bad in (0, -3, 1e9, 10**400, True, "12", None)),
    ],
)
def test_speed(fps: object, found: float) -> None:
    flow = one({"cols": 2, "col_meaning": "frame", "fps": fps}, (20, 20)).flow
    assert flow
    assert flow.fps == found


@pytest.mark.parametrize(
    ("name", "loop", "found"),
    [
        *(("walk", None, True), ("fire", None, False), ("die", None, False)),
        *(("fire", True, True), ("walk", False, False), ("walk", "nein", True)),
    ],
)
def test_what_runs_only_once(name: str, loop: object, found: bool) -> None:
    flow = one({"cols": 2, "col_meaning": "frame", "loop": loop}, (20, 20), name).flow
    assert flow
    assert flow.loop is found


def test_unknown_fields_disturb_nobody() -> None:
    known: Raw = {"cols": 2, "col_meaning": "frame"}
    strange: Raw = known | {
        "blend": "add",
        "passes": ["color", "normal", 7],
        "clips": [],
        "mood": {},
    }
    assert one(strange, (20, 20)) == one(known, (20, 20))


@pytest.mark.parametrize(
    ("data", "flaw"),
    [
        *((data, Flaw.UNREADABLE) for data in (b"", b'{"sheets":', b"\xff\xfe\xfa", b"[" * 99_999)),
        *((data, Flaw.NO_SHEETS) for data in (b"[]", b"7", b"{}", b'{"sheets": [1]}')),
        (b'{"cell_size": [4, 4], "sheets": {}}', Flaw.NO_SHEETS),
        (b'{"sheets": {"main": 7}}', Flaw.UNCLEAR),
    ],
)
def test_a_broken_json(data: bytes, flaw: Flaw) -> None:
    found = sprite(data, main_color=(4, 4))
    assert found.trouble == Trouble(flaw)


CHANGES: list[Raw] = [
    *({"cell_size": bad} for bad in (None, [10], [0, 4], [5000, 4], "10x20", [True, 4])),
    *({"cell_size": [float("inf"), 4]}, {"pivot": [1]}, {"pivot": [99_999, 0]}),
    *({"rows": bad} for bad in (0, -1, "zwei", 2.5, True, 60_000)),
    *({"wrap_rows": -2}, {"wrap_rows": "zwei"}),
    *({"rects": bad} for bad in ("nichts", [[1, 2]], [[-1, 0, 4, 4, 0, 0]], ["abcdef"], [7])),
    {"rects": [[0, 0, 4, 4, 0, float("nan")]]},
    *(
        {"cell_size": [10**400, 4]},
        {"pivot": [0, -(10**400)]},
        {"rects": [[0, 0, 4, 4, 10**400, 0]]},
    ),
]


@pytest.mark.parametrize("change", CHANGES)
def test_what_nobody_can_lay_out(change: Raw) -> None:
    found = one({"rows": 1, "cols": 1} | change, (10, 20))
    assert found.trouble == Trouble(Flaw.UNCLEAR)


def test_a_picture_that_does_not_fit_or_is_missing() -> None:
    walk = {"cols": 2, "col_meaning": "frame"}
    assert one(walk, (30, 20)).trouble == Trouble(
        Flaw.MISMATCH, "main_color.png", (20, 20), (30, 20)
    )
    outside = {"rects": [[0, 0, 4, 40, 0, 0]]}
    assert one(outside, (30, 20)).trouble == Trouble(
        Flaw.MISMATCH, "main_color.png", (4, 40), (30, 20)
    )
    assert one(walk, (0, 0)).trouble == Trouble(Flaw.NO_PICTURE, "main_color.png")
    top: Raw = {"cell_size": [10, 20], "sheets": {"walk": walk, "die": {}, "fire": {"passes": []}}}
    found = sprite(top, walk_color=(20, 20), fire_color=(10, 20))
    # Ein fehlender Bogen hält die anderen nicht auf.
    assert found.trouble is None
    assert {sheet.name: sheet.trouble for sheet in found.sheets} == {
        "walk": None,
        "die": Trouble(Flaw.NO_PICTURE, "die_color.png"),
        "fire": Trouble(Flaw.NO_PICTURE, "fire_color.png"),
    }
    # Ohne Farbe ist es kein Bild, außer die JSON will es so.
    only_glow = {"cell_size": [10, 20], "sheets": {"main": {"passes": ["color", "glow"]}}}
    [sheet] = sprite(only_glow, main_glow=(10, 20)).sheets
    assert sheet.trouble == Trouble(Flaw.NO_PICTURE, "main_color.png")
    only_glow = {"cell_size": [10, 20], "sheets": {"main": {"passes": ["glow"]}}}
    [sheet] = sprite(only_glow, main_glow=(10, 20)).sheets
    assert (sheet.trouble, list(sheet.layers)) == (None, ["glow"])


@pytest.mark.parametrize(
    ("sheets", "paths", "found"),
    [
        # Mehrere Dinge in einem Ordner: Der Name des Dings steht davor oder allein.
        (["spin"], ["hq_spin_color"], {"spin": "hq_spin_color"}),
        (["main"], ["hq_color"], {"main": "hq_color"}),
        (["idle", "spin"], ["hq", "hq_spin"], {"idle": "hq", "spin": "hq_spin"}),
        (["work", "x"], ["hq_work_color"], {"x": None, "work": "hq_work_color"}),
        # `gun_2` ist hier ein Bogen und keine Variante.
        (["hq_2"], ["hq_2_color"], {"hq_2": "hq_2_color"}),
    ],
)
def test_which_file_belongs_to_a_sheet(
    sheets: list[str], paths: list[str], found: dict[str, str | None]
) -> None:
    [entry] = library(
        *(f"b/{path}.png" for path in paths), json=["b/hq.json", "b/other.json"]
    ).entries.values()
    top: Raw = {"cell_size": [4, 4], "sheets": {name: {} for name in sheets}}
    measures = {member.file.id: Measure(4, 4) for member in entry.members}
    made = composed(json.dumps(top).encode(), entry, measures)
    assert {
        sheet.name: sheet.layers["color"].stem if "color" in sheet.layers else None
        for sheet in made.sheets
    } == found


def test_a_work_sheet_named_after_its_thing() -> None:
    [entry] = library("b/hq_work_color.png", json=["b/hq_work.json"]).entries.values()
    top: Raw = {"cell_size": [4, 4], "sheets": {"unload": {}, "work": {}}}
    made = composed(json.dumps(top).encode(), entry, {entry.members[0].file.id: Measure(4, 4)})
    assert [sheet.name for sheet in made.sheets if not sheet.trouble] == ["work"]


TANK = {
    "cell_size": [10, 20],
    "pivot": [5, 18],
    "sheets": {
        "fire": {"cols": 2, "col_meaning": "frame"},
        "turret": {"cell_size": [6, 6], "pivot": [3, 14]},
        "drive": {"cols": 2, "col_meaning": "frame", "cell_size": [30, 20], "pivot": [15, 18]},
        "body": {"passes": ["color", "shadow", "team", "glow"]},
    },
}


def test_a_still_puts_the_parts_on_top_of_each_other() -> None:
    small = (10, 20)
    found = sprite(
        TANK,
        body_color=small,
        body_shadow=small,
        body_team=small,
        body_glow=small,
        turret_color=(6, 6),
        turret_shadow=(6, 6),
        drive_color=(60, 20),
        fire_color=(20, 20),
    )
    assert [sheet.name for sheet in found.sheets] == ["body", "turret", "drive", "fire"]
    picture = still(found)
    # Breit genug für die Bewegung, die unter der Maus läuft; der Fußpunkt liegt auf (15, 18).
    assert picture.size == (30, 20)
    # Alle Schatten liegen unter allem anderen, und bei Tag leuchtet nichts.
    assert [(piece.file.stem, piece.at) for piece in picture.pieces] == [
        ("body_shadow", (10, 0)),
        ("turret_shadow", (12, 4)),
        ("body_color", (10, 0)),
        ("body_team", (10, 0)),
        ("turret_color", (12, 4)),
    ]


def test_a_still_of_something_that_only_moves() -> None:
    rects = [[], [0, 0, 1, 1, 0, 0], [1, 0, 2, 2, 7, 8], []]
    loop = {"rows": 1, "cols": 4, "col_meaning": "frame", "rects": rects}
    top = {"cell_size": [10, 20], "sheets": {"main": loop}}
    [piece] = still(sprite(top, main_color=(8, 8))).pieces
    assert piece.box == (0, 0, 1, 1)
    # Eine Explosion zeigt in der Mitte am meisten.
    top = {"cell_size": [10, 20], "sheets": {"main": loop | {"loop": False}}}
    [piece] = still(sprite(top, main_color=(8, 8))).pieces
    assert (piece.box, piece.at) == ((1, 0, 3, 2), (7, 8))
    top = {"cell_size": [10, 20], "sheets": {"main": loop | {"rects": [], "passes": ["glow"]}}}
    assert still(sprite(top, main_glow=(8, 8))) == Still((10, 20), ())


def drawn(picture: Still, images: dict[str, Image.Image]) -> Image.Image:
    def opened(each: File) -> BytesIO:
        data = BytesIO()
        images[each.stem].save(data, "PNG")
        return data

    made = PillowPreviews(None).compose("hafen", file("x"), picture, opened)
    return Image.open(BytesIO(made)).convert("RGBA")


def test_the_picture_of_a_sprite() -> None:
    red, white = Image.new("RGBA", (40, 40), "blue"), Image.new("RGBA", (40, 40), "white")
    white.paste((0, 0, 0, 0), (0, 0, 40, 20))
    whole = (0, 0, 40, 40)
    picture = Still(
        (60, 40),
        (
            Piece(file("a_color.png"), "color", whole, (-10, 0)),
            Piece(file("a_team.png"), "team", whole, (-10, 0)),
        ),
    )
    image = drawn(picture, {"a_color": red, "a_team": white})
    assert image.size == (60, 40)

    def near(at: tuple[int, int], colour: tuple[int, ...]) -> bool:
        pixel = image.getpixel(at)
        assert isinstance(pixel, tuple)
        return all(abs(one - other) < 12 for one, other in zip(pixel, colour, strict=True))

    assert near((10, 8), (0, 0, 255, 255))
    assert near((10, 32), (*TEAM, 255))
    pixel = image.getpixel((50, 20))
    assert isinstance(pixel, tuple)
    assert pixel[3] == 0


@pytest.mark.parametrize("mode", ["L", "RGB", "RGBA"])
def test_a_mask_without_transparency_only_says_how_much(mode: str) -> None:
    """So rendert Blender sie: schwarz, wo nichts ist, und die Schatten stehen schon im Bild."""
    grey = Image.new("RGBA", (40, 40), (200, 200, 200, 255))
    grey.paste((100, 100, 100, 255), (20, 0, 40, 40))
    grey.paste((0, 0, 0, 0), (0, 30, 40, 40))
    mask = Image.new(mode, (40, 40), "black")
    mask.paste("white", (0, 0, 40, 20))
    whole = (0, 0, 40, 40)
    picture = Still(
        (60, 40),
        (
            Piece(file("a_color.png"), "color", whole, (-10, 0)),
            Piece(file("a_team.png"), "team", whole, (-10, 0)),
        ),
    )
    image = drawn(picture, {"a_color": grey, "a_team": mask})
    bright, dark = ((*(each * shade // 255 for each in TEAM), 255) for shade in (200, 100))
    for at, wanted in {
        (4, 8): bright,
        (24, 8): dark,
        (4, 25): (200, 200, 200, 255),
        (24, 25): (100, 100, 100, 255),
    }.items():
        pixel = image.getpixel(at)
        assert isinstance(pixel, tuple)
        assert all(abs(one - other) < 14 for one, other in zip(pixel, wanted, strict=True)), at
    assert image.getpixel((4, 37))[3] == image.getpixel((50, 8))[3] == 0  # type: ignore[index]


def test_light_without_transparency_has_no_black_around_it() -> None:
    light = Image.new("RGB", (40, 40), "black")
    light.paste((240, 120, 40), (10, 10, 30, 30))
    picture = Still((40, 40), (Piece(file("a_glow.png"), "glow", (0, 0, 40, 40), (0, 0)),))
    image = drawn(picture, {"a_glow": light})
    middle, edge = image.getpixel((20, 20)), image.getpixel((2, 2))
    assert isinstance(middle, tuple)
    assert isinstance(edge, tuple)
    assert (middle[3], edge[3]) == (255, 0)
    assert abs(middle[0] - 240) < 14
    light.putalpha(Image.new("L", light.size, 128))
    half = drawn(picture, {"a_glow": light}).getpixel((20, 20))
    assert isinstance(half, tuple)
    assert abs(half[3] - 128) < 4


def test_a_building_site_is_shown_half_done() -> None:
    build = {"rows": 1, "cols": 6, "fps": 0, "row_meaning": "variant", "col_meaning": "stage"}
    site = {"cell_size": [10, 20], "sheets": {"build": build | {"passes": ["color"]}}}
    [piece] = still(sprite(site, build_color=(60, 20))).pieces
    assert piece.box == (30, 0, 40, 20)


def test_a_sprite_that_would_fill_the_memory_or_is_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    piece = Piece(file("a.png"), "color", (0, 0, 8, 8), (0, 0))
    large = drawn(Still((900, 600), (piece,)), {"a": Image.new("RGBA", (8, 8), "red")})
    assert large.size == (EDGE, 213)

    def gone(_: File) -> BytesIO:
        raise GoneError

    previews = PillowPreviews(None)
    with pytest.raises(GoneError):
        previews.compose("hafen", file("x"), Still((8, 8), (piece,)), gone)
    with pytest.raises(NoPreviewError):
        previews.compose("hafen", file("x"), Still((8, 8), (piece,)), lambda _: BytesIO(b"x"))
    monkeypatch.setattr(pillow_previews, "MOST_PIXELS", 99)
    with pytest.raises(NoPreviewError):
        previews.compose("hafen", file("x"), Still((10, 10), ()), gone)


def test_the_team_colour_of_a_tile_is_the_first_of_the_page() -> None:
    page = Path("src/officorama/buero/adapters/static/sprites.mjs").read_text(encoding="utf-8")
    first = page.partition("TEAMS = ")[2].partition('colour: "')[2][:7]
    assert first == "#{:02x}{:02x}{:02x}".format(*TEAM)
