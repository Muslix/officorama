"""Mediathek: Was gehört zusammen, wie heißt es, und wo steht es? (docs/spec.md, 3.11)"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.adapters.media_json import media_as_json, media_from
from officorama.mediathek.domain.bundles import order_of
from officorama.mediathek.domain.credits import Credit, credit_for
from officorama.mediathek.domain.media import Kind, kind_of, media_type
from officorama.mediathek.domain.order import Order
from tests.unit.media import file, library, names


def test_layers_and_variants_are_one_thing() -> None:
    folder = "game/assets/sprites/units/schlepper"
    found = library(
        *(f"{folder}/body_{layer}.png" for layer in ("glow", "team", "shadow", "color")),
        *(f"{folder}/cannon_{number}.png" for number in (10, 2, 1)),
    )
    [shelf] = found.shelves
    assert (shelf.group.name, shelf.group.folder) == ("units", "game/assets/sprites/units")
    body, cannon = shelf.entries
    assert [each.layer for each in body.members] == ["color", "shadow", "team", "glow"]
    assert (body.name, body.kind, body.size) == ("body", Kind.IMAGE, 4)
    assert (cannon.name, [each.variant for each in cannon.members]) == ("cannon", [1, 2, 10])


def test_what_only_looks_like_a_layer_or_variant_keeps_its_name() -> None:
    found = library(
        *("a/dream_team.png", "a/level_1.png", "a/walk_color.png"),
        *("a/messung_2025.png", "a/messung_2026.png", "a/_1.png"),
    )
    assert names(found) == {
        "a": ["_1", "dream_team", "level_1", "messung_2025", "messung_2026", "walk"]
    }


def test_digits_that_are_no_numbers_break_nothing() -> None:
    order = Order().rename("bilder", "Teil ②").rename("units", "Teil 10²")
    found = library(
        *("bilder/raster_10².png", "bilder/skizze ①.png", "bilder/skizze ².png", "units/a_².png"),
        *("units/a_٣.png", "units/a.png"),
        order=order,
    )
    assert names(found) == {
        "Teil ②": ["raster_10²", "skizze ²", "skizze ①"],
        "Teil 10²": ["a", "a_²"],
    }


@given(
    st.lists(st.text(st.characters(categories=("L", "N", "P", "Zs")) | st.sampled_from("0²①٣_ ")))
)
def test_every_name_has_a_place(given_names: list[str]) -> None:
    assert len(sorted(given_names, key=order_of)) == len(given_names)


@given(st.integers(0, 10**9), st.integers(0, 10**9))
def test_numbers_count_as_numbers(one: int, other: int) -> None:
    assert (order_of(f"kiste_{one}") < order_of(f"kiste_{other}")) is (one < other)


def test_picture_and_shadow_belong_together_also_without_color() -> None:
    [shelf] = library("a/kran_shadow.png", "a/kran.png").shelves
    [entry] = shelf.entries
    assert [each.file.name for each in entry.members] == ["kran.png", "kran_shadow.png"]


def test_a_picture_and_a_sound_of_the_same_name_are_two_things() -> None:
    [shelf] = library("a/tor.png", "a/tor.ogg", "a/tor.webm", "a/tor_auf.ogg").shelves
    assert {(entry.name, entry.kind) for entry in shelf.entries} == {
        ("tor", Kind.IMAGE),
        ("tor", Kind.SOUND),
        ("tor", Kind.FILM),
        ("tor_auf", Kind.SOUND),
    }
    assert len({entry.id for entry in shelf.entries}) == 4
    [sound] = [entry for entry in shelf.entries if entry.name == "tor" and entry.kind is Kind.SOUND]
    [open_] = [entry for entry in shelf.entries if entry.name == "tor_auf"]
    assert open_.belongs_to == sound.id


def test_work_and_construction_stand_next_to_their_building() -> None:
    folder = "sprites/buildings"
    found = library(
        *(f"{folder}/{name}_color.png" for name in ("gun_works_work", "gun_worksite", "hq")),
        *(f"{folder}/{name}_color.png" for name in ("gun_works_build_late", "gun_works")),
        f"{folder}/gun_works_build_color.png",
    )
    [shelf] = found.shelves
    assert [entry.name for entry in shelf.entries] == [
        *("gun_works", "gun_works_build", "gun_works_build_late", "gun_works_work"),
        *("gun_worksite", "hq"),
    ]
    home, *beside, site, hq = shelf.entries
    assert {entry.belongs_to for entry in beside} == {home.id}
    assert (home.belongs_to, site.belongs_to, hq.belongs_to) == (None, None, None)


def test_a_json_named_like_its_folder_describes_everything_in_it() -> None:
    folder = "sprites/units/rifleman"
    found = library(
        *(f"{folder}/{name}.png" for name in ("walk_color", "walk_shadow", "die_color")),
        *(f"{folder}/{name}.png" for name in ("body_color", "preview")),
        json=[f"{folder}/Rifleman.json"],
    )
    [shelf] = found.shelves
    preview, sprite = shelf.entries
    assert (preview.name, preview.kind) == ("preview", Kind.IMAGE)
    assert (sprite.name, sprite.kind) == ("rifleman", Kind.SPRITE)
    assert [each.sheet for each in sprite.members] == ["body", "die", "walk", "walk"]
    assert sprite.description == file(f"{folder}/Rifleman.json")
    # Die Seite von TB-39 liest die JSON, also gehört sie zu dem, was sie bekommt.
    assert sprite.description
    assert sprite.description.id in found.files


def test_a_single_json_of_any_name_describes_the_folder() -> None:
    found = library("units/schlepper/body_color.png", json=["units/schlepper/sprite.json"])
    assert names(found) == {"units": ["schlepper"]}
    assert names(library("kran_color.png", json=["sprite.json"])) == {"": ["sprite"]}
    two = ["units/schlepper/eins.json", "units/schlepper/zwei.json"]
    assert names(library("units/schlepper/body_color.png", json=two)) == {"units": ["body"]}


def test_several_jsons_in_a_folder_each_describe_their_own() -> None:
    folder = "sprites/buildings"
    found = library(
        *(f"{folder}/{name}.png" for name in ("hq_color", "hq_work_color", "hq_work_glow")),
        f"{folder}/zaun_color.png",
        json=[f"{folder}/hq.json", f"{folder}/hq_work.json"],
    )
    [shelf] = found.shelves
    assert [(entry.name, entry.kind, len(entry.members)) for entry in shelf.entries] == [
        ("hq", Kind.SPRITE, 1),
        ("hq_work", Kind.SPRITE, 2),
        ("zaun", Kind.IMAGE, 1),
    ]


def test_groups_come_from_the_first_folder_that_says_something() -> None:
    found = library(
        *("game/assets/sprites/units/schlepper/body.png", "game/assets/sprites/units/x.png"),
        *("game/assets/sounds/ui/klick.ogg", "art/output/kran/preview.png"),
        *("assets/images/logo.png", "titel.png"),
    )
    assert {shelf.group.folder: len(shelf.entries) for shelf in found.shelves} == {
        "": 1,
        "art/output": 1,
        "assets/images": 1,
        "game/assets/sounds": 1,
        "game/assets/sprites/units": 2,
    }


def test_the_user_renames_hides_and_adds_folders() -> None:
    paths = (
        "sprites/units/schlepper/a.png",
        "sprites/units/b.png",
        "output/c.png",
        "E:/Filme/x/d.mp4",
    )
    order = (
        Order()
        .rename("sprites/units", "Einheiten")
        .rename("Sprites/Units/Schlepper", "Der Laster")
        .hide("output")
        .add("E:/Filme")
    )
    found = library(*paths, order=order)
    assert names(found) == {"Der Laster": ["a"], "Einheiten": ["b"], "Filme": ["d"]}
    assert [group.folder for group in found.hidden] == ["output"]
    assert file("output/c.png").id not in found.files
    assert [shelf.group.added for shelf in found.shelves] == [False, False, True]

    back = order.show("Output").rename("sprites/units", "").rename("sprites/units/schlepper", "")
    assert names(library(*paths, order=back)) == {
        "Filme": ["d"],
        "output": ["c"],
        "units": ["b", "a"][::-1],
    }
    assert back.remove("e:/filme") == Order()


def test_hiding_the_top_hides_only_what_lies_there() -> None:
    found = library("titel.png", "bilder/a.png", order=Order().hide(""))
    assert names(found) == {"bilder": ["a"]}


def test_hiding_a_group_leaves_the_groups_below_it() -> None:
    paths = ("assets/titel.png", "assets/units/a.png", "assets/units/tief/b.png")
    assert names(library(*paths)) == {"assets": ["titel"], "units": ["a", "b"]}
    order = Order().hide("Assets")
    found = library(*paths, order=order)
    assert names(found) == {"units": ["a", "b"]}
    assert [group.folder for group in found.hidden] == ["Assets"]
    assert names(library(*paths, order=order.show("assets"))) == names(library(*paths))
    # Umgekehrt nimmt eine Gruppe alles mit, was in ihr liegt.
    assert names(library(*paths, order=Order().hide("assets/units"))) == {"assets": ["titel"]}


def test_a_hidden_group_stays_hidden_without_its_name() -> None:
    order = Order().rename("units/roh", "Rohes").hide("units/roh").rename("units/roh", "")
    assert names(library("units/a.png", "units/roh/b.png", order=order)) == {"units": ["a"]}


def test_an_added_folder_shows_even_below_a_hidden_one() -> None:
    order = Order().hide("output").add("output/gut")
    assert names(library("output/roh/a.png", "output/gut/b.png", order=order)) == {"gut": ["b"]}
    assert names(library("output/gut/b.png", order=order.hide("output/gut"))) == {}
    assert order.hide("output/gut").add("output/gut") == order


def test_an_empty_added_folder_can_be_removed_again() -> None:
    [shelf] = library(order=Order().add("E:/Leer")).shelves
    assert (shelf.group.name, shelf.entries) == ("Leer", ())


def test_the_mark_changes_only_with_what_the_page_shows() -> None:
    mark = library("a/b.png").mark
    assert library("a/b.png").mark == mark
    assert library("a/c.png").mark != mark
    assert library("a/b.png", order=Order().rename("a", "Neu")).mark != mark


def test_only_known_kinds_count() -> None:
    assert (kind_of("a/B.PNG"), kind_of("a/b.gd"), kind_of("png")) == (Kind.IMAGE, None, None)
    assert (media_type("a.svg"), media_type("a.html")) == ("image/svg+xml", None)


TABLE = """# Credits

| File | Source | License |
| --- | --- | --- |
| `mg_*.ogg` | [Kiste](https://kiste.example/mg) | CC0 |
| explosion.ogg | https://knall.example | CC BY-SA 4.0 |
| ohne.ogg | – | |

## Kenney UI Pack (CC0)

Von https://kenney.example, alles frei.

- ui_klick.ogg
- sounds/ui/

## Selbst gemacht

* hafen.png von Mira
- Ordner allein: /
"""


@pytest.mark.parametrize(
    ("path", "credit"),
    [
        ("sounds/mg_1.ogg", Credit("Kiste · https://kiste.example/mg", "CC0")),
        ("sounds/explosion.ogg", Credit("https://knall.example", "CC BY-SA 4.0")),
        ("sounds/ohne.ogg", Credit(None, None)),
        ("a/ui_klick.ogg", Credit("Kenney UI Pack (CC0) · https://kenney.example", "CC0")),
        (
            "assets/sounds/ui/tor.ogg",
            Credit("Kenney UI Pack (CC0) · https://kenney.example", "CC0"),
        ),
        ("hafen.png", Credit("Selbst gemacht · hafen.png von Mira", None)),
        ("sounds/hafen.ogg", None),
        ("klick.ogg", None),
    ],
)
def test_source_and_licence(path: str, credit: Credit | None) -> None:
    assert credit_for([file("x.png"), file(path)], TABLE) == credit


@pytest.mark.parametrize(
    ("line", "path", "source"),
    [
        ("- `*.ogg` von Kenney, CC0", "sounds/a.ogg", "*.ogg von Kenney, CC0"),
        ("*.ogg von Kenney, CC0", "sounds/a.ogg", "*.ogg von Kenney, CC0"),
        ("- `*_loop.ogg`: Kenney, CC0", "wind_loop.ogg", "*_loop.ogg: Kenney, CC0"),
        ("- *_loop.ogg: Kenney, CC0", "loop.ogg", None),
        ("- `*_loop.*` Kenney, CC0", "wind_loop.wav", "*_loop.* Kenney, CC0"),
        ("- **klick.ogg**: Kenney, CC0", "ui/klick.ogg", "klick.ogg: Kenney, CC0"),
        ("- *klick.ogg* Kenney, CC0", "ui/klick.ogg", "klick.ogg Kenney, CC0"),
        ("- *klick.ogg* Kenney, CC0", "ui/doppelklick.ogg", None),
        ("- tor_auf_zu.ogg Kenney, CC0", "tor_auf_zu.ogg", "tor_auf_zu.ogg Kenney, CC0"),
        ("- ./ui/klick.ogg. Kenney, CC0", "ui/klick.ogg", "./ui/klick.ogg. Kenney, CC0"),
    ],
)
def test_stars_stand_for_names_or_for_emphasis(line: str, path: str, source: str | None) -> None:
    assert credit_for([file(path)], line) == (Credit(source, "CC0") if source else None)


@pytest.mark.parametrize(
    ("line", "path", "known"),
    [
        ("- `Wind Loop.ogg` von Mira, CC0", "sounds/Wind Loop.ogg", True),
        ("- `Wind Loop.ogg` von Mira, CC0", "sounds/Loop.ogg", False),
        ("| Wind Loop.ogg | Mira | CC0 |", "sounds/Wind Loop.ogg", True),
        ("| Wind Loop.ogg | Mira | CC0 |", "sounds/Loop.ogg", False),
        ("| Wind Loop.ogg, Regen.ogg | CC0 |", "Wind Loop.ogg", True),
        ("| Wind Loop.ogg, Regen.ogg | CC0 |", "Regen.ogg", True),
        ("| Wind Loop.ogg, Regen.ogg | CC0 |", "Loop.ogg", False),
        ("| `a.ogg` und `b.ogg` | CC0 |", "b.ogg", True),
        ("| a.ogg und b.ogg | CC0 |", "b.ogg", True),
        ("- `a.ogg b.ogg` CC0", "b.ogg", True),
        ("| Klick (ui_klick.ogg) | CC0 |", "ui_klick.ogg", True),
        ("- `Loop (1).ogg` CC0", "Loop (1).ogg", True),
        ("- `kiste[1].png` CC0", "kiste[1].png", True),
        ("- `kiste[1].png` CC0", "kiste1.png", False),
    ],
)
def test_names_with_spaces_are_one_name(line: str, path: str, known: bool) -> None:
    found = credit_for([file(path)], line)
    assert (found is not None) is known
    assert found is None or found.licence == "CC0"


@pytest.mark.parametrize(
    ("name", "above", "elsewhere"),
    [
        ("*.png", True, False),
        ("**/*.png", True, False),
        ("units/*.png", True, False),
        ("units/", True, False),
        ("assets/units/*.png", True, True),
        ("/assets/units/", True, True),
        ("panzer.png", True, True),
        ("units/panzer.png", True, True),
    ],
)
def test_credits_of_another_folder_must_be_exact(name: str, above: bool, elsewhere: bool) -> None:
    files, line = [file("assets/units/panzer.png")], f"- `{name}` von Kit, CC0"
    assert (credit_for(files, line) is not None) is above
    assert (credit_for(files, line, above=False) is not None) is elsewhere


def test_a_table_without_such_columns_is_read_like_text() -> None:
    text = "| Name | Notiz |\n| --- | --- |\n| tor.ogg | MIT, von Kai |\n"
    assert credit_for([file("tor.ogg")], text) == Credit("tor.ogg | MIT, von Kai |", "MIT")


def test_the_order_survives_the_settings() -> None:
    order = Order(("art/output",), {"": "Allerlei", "sprites": "Bilder"}, ("E:/Filme", "F:/"))
    assert media_from(media_as_json(order)["mediathek"]) == order
    assert media_as_json(Order()) == {}


def test_settings_written_by_hand_may_be_wrong() -> None:
    raw: object = {
        "ausgeblendet": ["art\\output\\", 7, "art/output"],
        "namen": {"a": "", "b": 3, "c/": "Gut"},
        "dazu": ["E:\\", "", None],
    }
    assert media_from(raw) == Order(("art/output",), {"c": "Gut"}, ("E:/",))
    wrong: tuple[object, ...] = (None, 7, [], {"ausgeblendet": "x", "namen": [], "dazu": {}})
    for nonsense in wrong:
        assert media_from(nonsense) == Order()


def test_a_name_for_the_very_top_leaves_the_folders_alone() -> None:
    named = Order().rename("", "Lose Bilder")
    found = library("a.png", "units/b.png", "D:/Filme/c.webm", order=named.add("D:/Filme"))
    assert names(found) == {"Lose Bilder": ["a"], "units": ["b"], "Filme": ["c"]}
