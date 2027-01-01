"""Die Arbeits- und Bauszenen der Gebäude: `pieces`, `clips` und `stages`, je ein kleines Beispiel,
und das ruhende Gebäude darunter. Die Beispiele folgen dem Format aus Spec 3.11."""

import json
from typing import Any, cast

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.scenes import (
    LONGEST_HOLD,
    Part,
    Scenes,
    Stage,
    UnclearScenesError,
    scenes_of,
)
from officorama.mediathek.domain.sprites import (
    Flaw,
    Flow,
    Rest,
    Sheet,
    Sprite,
    Trouble,
    composed,
    still,
)
from tests.unit.media import library

type Raw = dict[str, Any]
type Size = tuple[int, int]
FRAMES: Raw = {"rows": 2, "cols": 4, "row_meaning": "frame", "col_meaning": "frame"}
TOP: Raw = {"cell_size": [10, 20], "pivot": [5, 18]}
SHEET = (40, 40)


def entries(sizes: dict[str, Size], *json: str) -> dict[str, Entry]:
    paths = [f"b/{stem}.png" for stem in sizes]
    found = library(*paths, json=[f"b/{name}.json" for name in json]).entries.values()
    return {entry.name: entry for entry in found}


def made(sheets: Raw, below: Raw | None = None, **sizes: Size) -> Sprite:
    """`halle_work.json` mit diesen Bögen, dazu `halle.json`, wenn `below` sie nennt."""
    there = entries(sizes, "halle_work", *(["halle"] if below else []))
    work, hall = there["halle_work"], there.get("halle")
    assert work.rest == hall
    measures = {
        member.file.id: Measure(*sizes[member.file.stem])
        for entry in there.values()
        for member in entry.members
    }

    def read(entry: Entry, content: Raw, rest: Rest | None = None) -> Sprite:
        return composed(json.dumps(TOP | {"sheets": content}).encode(), entry, measures, rest)

    if hall is None:
        return read(work, sheets)
    return read(work, sheets, Rest(hall, read(hall, below) if below else None))


def work(more: Raw, size: Size = SHEET) -> Sheet:
    [found] = made({"work": FRAMES | more}, halle_work_color=size).sheets
    return found


def test_a_picture_made_of_pieces() -> None:
    pieces = [[], [[0, 0, 4, 5, 3, 9], [4, 0, 6, 7, -1, 2]], None, [[], [1, 1, 0, 0, 0, 0]]]
    found = work({"pieces": pieces})
    # Leer heißt: In diesem Bild ist nichts zu zeichnen. Was fehlt, ist auch leer.
    assert found.pictures == ((), ((0, 0, 4, 5, 3, 9), (4, 0, 6, 7, -1, 2)), *((),) * 6)
    assert found.flow
    assert found.flow.offsets == tuple(range(8))
    assert (found.trouble, found.scenes, found.on_top) == (None, None, True)
    # Ohne Zeilen und Spalten ist es ein Ablauf.
    [alone] = made({"work": {"pieces": pieces}}, halle_work_color=SHEET).sheets
    assert alone.flow
    assert alone.flow.offsets == (0, 1, 2, 3)


def test_a_piece_outside_of_the_sheet() -> None:
    found = work({"pieces": [[[0, 0, 4, 5, 0, 0]], [[38, 0, 4, 50, 0, 0]]]})
    assert found.trouble == Trouble(Flaw.MISMATCH, "halle_work_color.png", (42, 50), SHEET)


@pytest.mark.parametrize("bad", ["nichts", [7], [[7]], [[[1, 2, 3]]], [[[-1, 0, 1, 1, 0, 0]]], {}])
def test_pieces_nobody_can_lay_out(bad: object) -> None:
    trouble = work({"pieces": bad}).trouble
    # Ein leeres Feld ist keins: Dann ist es ein Raster.
    assert trouble == (Trouble(Flaw.UNCLEAR) if bad else None)


def test_clips_are_scenes_in_the_idle_time() -> None:
    clips = [
        {"from": 0, "frames": 3, "weight": 4, "hold": 2, "sound": [[0, "tor"], [2, " kran "]]},
        {"from": 3, "frames": 5, "weight": 0.5, "repeat": False, "hold": [4, 1.5], "mood": "müde"},
        {"from": 7},
    ]
    found = work({"clips": clips})
    assert found.scenes == Scenes(
        (
            Part(0, 3, weight=4.0, hold=(2.0, 2.0), sounds=((0, "tor"), (2, "kran"))),
            Part(3, 5, weight=0.5, repeat=False, hold=(1.5, 4.0)),
            Part(7, 1),
        )
    )
    # Eine Szene ist ein Ablauf, auch wenn es niemand dazuschreibt.
    [plain] = made({"work": {"cols": 4, "clips": {"from": 1}}}, halle_work_color=(40, 20)).sheets
    assert (plain.scenes, plain.axes) == (Scenes((Part(1, 1),)), ())


def test_the_stages_of_the_work() -> None:
    stages = [
        {"loop": {"from": 0, "frames": 1, "state": 0}},
        {
            "at": 0.1,
            "intro": {"from": 1, "frames": 2, "state": 1},
            "loop": {"from": 3, "frames": 2, "state": 2, "gags": [{"from": 7}]},
            "alt": [{"from": 5}],
        },
        {"scenes": [{"from": 6, "weight": 2}], "gags": {"from": 0}},
        {},
    ]
    found = work({"stages": stages}).scenes
    assert found == Scenes(
        stages=(
            Stage(0.0, None, (Part(0, 1, 0),)),
            Stage(0.1, Part(1, 2, 1), (Part(3, 2, 2), Part(5, 1)), (), (Part(7, 1),)),
            # Ohne `at` teilen sich die Abschnitte nach dem Leerlauf den Fortschritt.
            Stage(1 / 3, None, (), (Part(6, 1, weight=2.0),), (Part(0, 1),)),
            Stage(2 / 3),
        )
    )
    assert found
    assert [part.start for part in found.parts] == [0, 1, 3, 5, 7, 6, 0]


UNKNOWN: list[Raw] = [
    *({"clips": bad} for bad in cast("list[object]", ["Bau", 7, [7], [{}]])),
    *({"clips": [{"from": bad}]} for bad in (-1, True, 2.5, 8)),
    *({"clips": [{"from": 0} | bad]} for bad in ({"frames": 9}, {"frames": 0}, {"state": "a"})),
    *({"stages": bad} for bad in ("Bau", ["Bau"], [{"loop": 7}], [{"intro": {"frames": 2}}])),
    *({"stages": [{}, {"at": bad}]} for bad in (2, -1, "halb", True, 10**400)),
    {"stages": [{"alt": "keins"}]},
    # Das Format wächst: Nennt kein Abschnitt etwas Bekanntes, gibt es nichts abzuspielen.
    {"stages": [{}]},
    {"stages": [{"at": 0}, {"at": 0.5, "sequence": {"from": 0, "frames": 8}}]},
]


@pytest.mark.parametrize("bad", UNKNOWN)
def test_an_unknown_structure_shows_the_whole_sheet(bad: Raw) -> None:
    found = work(bad)
    assert (found.trouble, found.scenes) == (Trouble(Flaw.SCENES), None)


@pytest.mark.parametrize(
    ("more", "part"),
    [
        ({"weight": "viel"}, Part(0, 1)),
        ({"weight": 0}, Part(0, 1, weight=0.0)),
        *(({"hold": bad}, Part(0, 1)) for bad in ("lang", [], [1, "x"], -2, None)),
        ({"hold": 10**9}, Part(0, 1, hold=(LONGEST_HOLD, LONGEST_HOLD))),
        ({"sound": "tor"}, Part(0, 1)),
        (
            {"sound": [[0], 7, [-1, "a"], [True, "b"], [0, " "], [0, "c"]]},
            Part(0, 1, sounds=((0, "c"),)),
        ),
    ],
)
def test_what_is_only_an_extra_does_not_stop_a_scene(more: Raw, part: Part) -> None:
    assert scenes_of({"clips": [{"from": 0} | more]}, 4) == Scenes((part,))


JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=4),
    lambda inner: (
        st.lists(inner, max_size=3)
        | st.dictionaries(
            st.sampled_from(
                ["from", "frames", "at", "loop", "intro", "alt", "scenes", "gags", "hold"]
            ),
            inner,
            max_size=4,
        )
    ),
    max_leaves=12,
)


@given(clips=JSON, stages=JSON, count=st.integers(1, 20))
def test_whatever_it_says_no_picture_is_beyond_the_sheet(
    clips: object, stages: object, count: int
) -> None:
    try:
        found = scenes_of({"clips": clips, "stages": stages}, count)
    except UnclearScenesError:
        return
    if found:
        assert all(0 <= part.start < part.start + part.frames <= count for part in found.parts)
        assert all(0 <= stage.at <= 1 for stage in found.stages)


@given(clips=JSON, stages=JSON)
@example(clips=None, stages=[{}])
def test_whatever_it_says_there_is_a_tile_or_a_reason(clips: object, stages: object) -> None:
    found = made({"work": FRAMES | {"clips": clips, "stages": stages}}, halle_work_color=SHEET)
    assert found.trouble or still(found).pieces


STATES: Raw = {"cell_size": [6, 6], "pivot": [3, 5], "cols": 3, "col_meaning": "state"}
SCENES: Raw = FRAMES | {
    "stages": [{"loop": {"from": 0}}, {"loop": {"from": 4, "frames": 3, "state": 2}}],
    "pieces": [[], [], [], [], [], [[0, 0, 4, 4, 1, 1], [4, 0, 4, 4, 5, 5]]],
}


def test_the_states_belong_to_the_scenes() -> None:
    found = made(
        {"state": STATES, "unload": FRAMES, "work": SCENES},
        halle_work_state_color=(18, 6),
        halle_work_unload_color=SHEET,
        halle_work_color=SHEET,
    )
    # Die Arbeit zuerst, dann das Entladen. Die Zustände stehen nicht für sich da.
    [scene, unload] = found.sheets
    assert (scene.name, unload.name) == ("work", "unload")
    assert unload.states is None
    assert scene.states
    assert (scene.states.cell, scene.states.pivot, scene.states.axes) == ((6, 6), (3, 5), ())
    assert scene.states.flow == Flow((0, 1, 2), 10.0, loop=False)
    # Ohne Szenen ist es ein Bogen wie jeder andere.
    [alone] = made({"state": STATES}, halle_work_state_color=(18, 6)).sheets
    assert [axis.name for axis in alone.axes] == ["state"]


def test_a_missing_sheet_of_states_is_named() -> None:
    found = made({"state": STATES, "work": SCENES}, halle_work_color=SHEET)
    assert {sheet.name: sheet.trouble for sheet in found.sheets} == {
        "work": None,
        "state": Trouble(Flaw.NO_PICTURE, "state_color.png"),
    }
    assert found.sheets[0].states is None


def test_the_resting_building_lies_below() -> None:
    small = (10, 20)
    below: Raw = {"spin": {"cols": 2, "col_meaning": "frame"}, "idle": {}}
    found = made(
        {"work": SCENES, "state": STATES},
        below,
        halle_work_color=SHEET,
        halle_work_shadow=SHEET,
        halle_color=small,
        halle_spin_color=(20, 20),
        # Nach dem Gebäude benannt, aber von der Arbeit beschrieben.
        halle_state_color=(18, 6),
    )
    idle, scene = found.sheets
    assert (idle.name, idle.flow, scene.name, scene.on_top) == ("idle", None, "work", True)
    assert [file.name for file in idle.layers.values()] == ["halle_color.png"]
    assert scene.states
    assert [file.name for file in scene.states.layers.values()] == ["halle_state_color.png"]
    assert found.rest
    assert (found.rest.name, found.without_rest) == ("halle", False)

    # Die Kachel zeigt das Gebäude, was schon fest steht und die Arbeit, alles am selben Fußpunkt.
    picture = still(found)
    assert picture.size == small
    assert [(piece.file.stem, piece.box, piece.at) for piece in picture.pieces] == [
        ("halle_work_shadow", (0, 0, 4, 4), (1, 1)),
        ("halle_work_shadow", (4, 0, 8, 4), (5, 5)),
        ("halle_color", (0, 0, 10, 20), (0, 0)),
        ("halle_state_color", (12, 0, 18, 6), (2, 13)),
        ("halle_work_color", (0, 0, 4, 4), (1, 1)),
        ("halle_work_color", (4, 0, 8, 4), (5, 5)),
    ]


def test_a_building_that_moves_at_rest_stands_still_below() -> None:
    found = made(
        {"work": SCENES},
        {"idle": {"cols": 2, "clips": [{"from": 0, "frames": 2}]}},
        halle_work_color=SHEET,
        halle_color=(20, 20),
    )
    assert [(sheet.name, sheet.flow is None) for sheet in found.sheets] == [
        ("idle", True),
        ("work", False),
    ]


def test_states_the_json_of_the_building_describes() -> None:
    found = made(
        {"work": SCENES},
        {"idle": {}, "state": STATES},
        halle_work_color=SHEET,
        halle_color=(10, 20),
        halle_state_color=(18, 6),
    )
    assert [sheet.name for sheet in found.sheets] == ["idle", "work"]
    assert found.sheets[1].states


def test_a_building_without_a_json_lies_below_when_it_fits() -> None:
    fits = made({"work": SCENES}, halle_work_color=SHEET, halle_color=(10, 20), halle_glow=(10, 20))
    idle, _ = fits.sheets
    assert (idle.cell, idle.pivot, idle.pictures) == ((10, 20), (5, 18), (((0, 0, 10, 20, 0, 0),),))
    assert sorted(idle.layers) == ["color", "glow"]
    other = made({"work": SCENES}, halle_work_color=SHEET, halle_color=(12, 20))
    assert ([sheet.name for sheet in other.sheets], other.without_rest) == (["work"], True)
    # Eine JSON, mit der niemand etwas anfangen kann, hilft auch nicht.
    broken = made({"work": SCENES}, {"idle": {}}, halle_work_color=SHEET, halle_color=(12, 20))
    assert broken.without_rest


def test_who_brings_a_body_needs_no_building_below() -> None:
    found = made(
        {"idle": {}, "work": SCENES, "build": FRAMES | {"clips": [{"from": 0}]}},
        halle_work_idle_color=(10, 20),
        halle_work_color=SHEET,
        halle_work_build_color=SHEET,
        halle_color=(10, 20),
    )
    assert [(sheet.name, sheet.on_top) for sheet in found.sheets] == [
        ("idle", False),
        ("work", True),
        # Beim Bauen steht das fertige Gebäude noch nicht da.
        ("build", False),
    ]
    assert not found.without_rest


def test_the_tile_of_scenes_without_stages() -> None:
    found = made({"work": FRAMES | {"clips": [{"from": 4, "frames": 3}]}}, halle_work_color=SHEET)
    [piece] = still(found).pieces
    # Aus der Mitte der Szene: Bild 5 liegt in der zweiten Zeile.
    assert piece.box == (10, 20, 20, 40)
    beyond = SCENES | {"stages": [{"loop": {"from": 5, "state": 9}}]}
    found = made(
        {"work": beyond, "state": STATES}, halle_work_color=SHEET, halle_work_state_color=(18, 6)
    )
    assert {piece.file.stem for piece in still(found).pieces} == {"halle_work_color"}


def test_a_work_scene_changes_with_its_building() -> None:
    there = entries({"halle_color": (1, 1), "halle_work_color": (1, 1)}, "halle", "halle_work")
    work, hall = there["halle_work"], there["halle"]
    assert work.rest is not None
    assert work.rest.files == hall.files
    assert (hall.rest, hall.described_ns, work.described_ns) == (None, 0, 0)
    assert entries({"halle_color": (1, 1)})["halle"].described_ns is None
    # Ohne eigene JSON ist es ein Bild wie jedes andere.
    assert entries({"halle_color": (1, 1), "halle_work_color": (1, 1)})["halle_work"].rest is None
