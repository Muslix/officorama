"""Aufräumen (docs/spec.md, 3.11): Was wird nicht gebraucht, was ist doppelt, zu groß, unvollständig
oder ohne Herkunft? Mit einem kleinen Spiel als Beispiel."""

import json
from collections.abc import Iterable, Mapping
from io import FileIO
from pathlib import Path
from typing import BinaryIO, cast

import pytest

from officorama.buero.adapters.media_json import media_as_json, media_from
from officorama.mediathek.adapters.measures import measure
from officorama.mediathek.adapters.pillow_previews import PillowPreviews
from officorama.mediathek.adapters.project_media import ProjectMedia
from officorama.mediathek.application import tidying
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.application.tidying import Tidying
from officorama.mediathek.domain.findings import Finding, Reason, Survey
from officorama.mediathek.domain.mentions import Mentions, references
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import UnknownMediumError
from tests.unit.media import put, there


class Game:
    """Ein kleines Spiel, dessen Dateien jeder Test selbst hinlegt."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.media = ProjectMedia(folder, lambda path: path.open("rb"), there, with_git=False)
        self.tidying = Tidying(Browsing(lambda _: self.media, PillowPreviews(None), measure))

    def pictures(self, *paths: str) -> None:
        """Jede mit anderem Inhalt."""
        for path in paths:
            put(self.folder, path, data=path.encode())

    def write(self, path: str, text: str) -> None:
        put(self.folder, path, data=text.encode())

    def look(self, order: Order | None = None) -> Survey:
        return self.tidying.look(str(self.folder), order or Order())

    def of(self, reason: Reason, order: Order | None = None) -> list[Finding]:
        return [each for each in self.look(order).findings if each.reason is reason]

    def unused(self, order: Order | None = None) -> list[str]:
        return sorted(finding.name for finding in self.of(Reason.UNUSED, order))


@pytest.fixture
def game(tmp_path: Path) -> Game:
    return Game(tmp_path)


def test_what_nobody_names_is_probably_unused(game: Game) -> None:
    game.pictures("assets/kran.png", "assets/tor.png", "assets/alt.png", "assets/logo.svg")
    game.pictures("assets/Wind Loop.ogg", "assets/Alter Loop.ogg", "assets/bild-im-text.png")
    game.write("spiel/hafen.gd", 'var a = preload("res://assets/kran.png")\nplay("Wind Loop")')
    game.write("daten/tore.json", '{"tore": ["TOR"]}')
    game.write("README.md", "Das alt sieht man nicht. ![Bild](assets/bild-im-text.png)")
    found = game.of(Reason.UNUSED)
    assert sorted(each.name for each in found) == ["Alter Loop", "alt", "logo"]
    [logo] = [each for each in found if each.name == "logo"]
    assert (logo.paths, logo.size) == (("assets/logo.svg",), len("assets/logo.svg"))


@pytest.mark.parametrize(
    ("code", "used"),
    [
        ('var path = "res://art/%s_work.png" % id\nvar id = "kran"', "kran_work"),
        ('var path = "res://art/" + id + "_work.png"\nvar id = "kran"', "kran_work"),
        ('play("mg_" + str(number))', "mg_7"),
        ('play("mg_%02d" % number)', "mg_07"),
        ('play("mg" + str(number))', "mg12"),
        ("play(`mg_${number}`)", "mg_7"),
        ('play(f"{row["id"]}_fire")\nlist = ["mg"]', "mg_fire"),
        ('load("%s_%s" % [unit, state])\nstates = ["idle"]\nunits = ["kran"]', "kran_idle"),
        ('load(unit + "_" + state)\nstates = ["idle"]\nunits = ["kran"]', "kran_idle"),
        ('load(unit + "_im_" + state)\nx = ["bau", "gross_kran"]', "gross_kran_im_bau"),
        ('load("%s_build" % base)\nbase = "tank_%d" % size', "tank_2_build"),
        ('glob("explosion_*.png")\nx = "gross"', "explosion_gross"),
        ('load("res://art/kachel/%d.png" % number)', "kachel/3"),
        ('icon("klick-laut")', "klick-laut"),
    ],
)
def test_a_name_put_together_is_not_unused(game: Game, code: str, used: str) -> None:
    game.pictures(f"art/{used}.png", "art/niemand_kennt_mich.png")
    game.write("spiel.gd", code)
    assert game.unused() == ["niemand_kennt_mich"]


def test_a_pattern_does_not_excuse_everything(game: Game) -> None:
    """Sonst fände das Büro in keinem Spiel mehr etwas."""
    game.pictures("art/kran_work.png", "art/verworfen_work.png", "art/mg_alt.png")
    game.write("spiel.gd", 'load("%s_work" % id)\nplay("mg_" + str(number))\nvar id = "kran"')
    game.write("noch_mal.gd", 'load("%s_work" % id)\nload("%s_passt_zu_nichts" % id)')
    assert game.unused() == ["mg_alt", "verworfen_work"]


def sprite(**sheets: list[str]) -> str:
    return json.dumps({"sheets": {name: {"passes": passes} for name, passes in sheets.items()}})


def test_a_sprite_does_not_vouch_for_itself(game: Game) -> None:
    for name in ("kran", "bagger"):
        game.pictures(f"units/{name}/walk_color.png")
        game.write(f"units/{name}/{name}.json", f'{{"name": "{name}", "sheets": {{"walk": {{}}}}}}')
    game.write("spiel.gd", 'spawn("kran")\nplay("walk")')
    [bagger] = game.of(Reason.UNUSED)
    assert bagger.paths == ("units/bagger/walk_color.png", "units/bagger/bagger.json")
    # Nennt ein anderes Sprite es, wird es gebraucht.
    game.write("units/kran/kran.json", '{"sheets": {}, "laedt": "bagger"}')
    assert game.unused() == []


def test_a_preview_beside_its_sprite_is_there_for_people(game: Game) -> None:
    game.pictures("units/kran/walk_color.png", "units/kran/preview_walk.png", "art/preview.png")
    game.write("units/kran/kran.json", sprite(walk=["color"]))
    game.write("spiel.gd", 'spawn("kran")')
    assert game.unused() == ["preview"]


def test_godot_may_name_a_uid_instead(game: Game) -> None:
    game.pictures("art/kran.png", "art/alt.png", "art/ohne.png")
    for name, uid in (("kran", "b1x"), ("alt", "c2y")):
        game.write(f"art/{name}.png.import", f'[remap]\nuid="uid://{uid}"\npath="res://x"')
    game.write("art/ohne.png.import", "[remap]")
    game.write("hafen.tscn", '[ext_resource type="Texture2D" uid="uid://b1x" id="1"]')
    assert game.unused() == ["alt", "ohne"]


def test_without_code_nobody_knows_what_is_unused(game: Game) -> None:
    game.pictures("a.png")
    game.write("README.md", "Nur Bilder.")
    assert game.look() == Survey((), has_code=False, complete=True)


def test_an_added_folder_is_not_unused(game: Game) -> None:
    game.pictures("build/a.png", "art/b.png")
    game.write("spiel.gd", "pass")
    assert game.unused(Order(added=("build",))) == ["b"]


def test_the_same_content_twice(game: Game) -> None:
    for name in ("kran", "kran_kopie"):
        for sheet in ("walk", "idle"):
            put(game.folder, f"units/{name}/{sheet}_color.png", data=f"{sheet}!".encode())
        put(game.folder, f"units/{name}/walk_shadow.png", data=b"leer")
        game.write(f"units/{name}/{name}.json", '{"sheets": {}}')
    put(game.folder, "a/leer.png", "b/leer.png", data=b"")
    put(game.folder, "a/anders.png", data=b"xxxxx")
    [found] = game.of(Reason.TWICE)
    assert sorted(found.paths) == [
        *("units/kran/idle_color.png", "units/kran/walk_color.png"),
        *("units/kran_kopie/idle_color.png", "units/kran_kopie/walk_color.png"),
    ]
    assert found.size == 10  # So viel wäre ohne die Kopie frei.
    # Zwei Inhalte: Wer von allen vieren nur eine Datei behielte, verlöre einen davon.
    assert sorted(map(sorted, found.same)) == [
        ["units/kran/idle_color.png", "units/kran_kopie/idle_color.png"],
        ["units/kran/walk_color.png", "units/kran_kopie/walk_color.png"],
    ]


def test_two_variants_may_be_the_same_too(game: Game) -> None:
    put(game.folder, "a/kiste_1.png", "a/kiste_2.png", data=b"gleich")
    [found] = game.of(Reason.TWICE)
    assert (found.name, found.paths) == ("kiste", ("a/kiste_1.png", "a/kiste_2.png"))


def test_much_larger_than_its_neighbours(game: Game) -> None:
    for number in range(4):
        put(game.folder, f"dinge/ding{number}.png", data=b"x" * (20_000 + number))
        put(game.folder, f"wenige/ding{number}.png", data=b"x" * (100 + number))
        put(game.folder, f"dinge/ding{number}_shadow.png", data=b"x" * (10 + number))
    put(game.folder, "dinge/riese.png", data=b"x" * 80_008)
    put(game.folder, "dinge/gross.ogg", data=b"x" * 900_000)
    [found] = game.of(Reason.LARGE)
    assert (found.name, found.size, found.usual) == ("riese", 80_008, 20_002)
    # Unter 64 KB lohnt es nicht.
    put(game.folder, "wenige/ding9.png", data=b"x" * 65_000)
    assert [each.name for each in game.of(Reason.LARGE)] == ["riese"]


def missing(findings: Iterable[Finding]) -> Mapping[str, tuple[str, ...]]:
    return {path: each.named_in for each in findings for path in each.missing}


def test_a_layer_that_is_not_there(game: Game) -> None:
    game.pictures("units/kran/walk_color.png", "units/kran/idle.png", "units/kran/idle_glow.png")
    game.write(
        "units/kran/kran.json",
        sprite(walk=["color", "shadow", "normal"], idle=["color", "glow"], die=["color"], x=[]),
    )
    game.pictures("dinge/tor_glow.png", "dinge/tor_shadow.png", "dinge/kiste_2_shadow.png")
    game.pictures("dinge/kiste_1_color.png", "allein_team.png")
    assert missing(game.of(Reason.INCOMPLETE)) == {
        "units/kran/walk_shadow.png": ("units/kran/kran.json",),
        "units/kran/die_color.png": ("units/kran/kran.json",),
        "dinge/tor_color.png": (),
        "dinge/kiste_2_color.png": (),
    }


def test_a_whole_sheet_is_missing_beside_other_sprites(game: Game) -> None:
    for name in ("tank", "jeep"):
        game.pictures(f"units/{name}_walk_color.png")
        game.write(f"units/{name}.json", sprite(die=["color"], walk=["color"]))
    assert missing(game.of(Reason.INCOMPLETE)) == {
        "units/tank_die_color.png": ("units/tank.json",),
        "units/jeep_die_color.png": ("units/jeep.json",),
    }


@pytest.mark.parametrize(
    "about",
    ['{"sheets": {"rumpf": {"passes": ["color", "glow"]}, "b": 7}}', '{"sheets": ', '["sheets"]'],
)
def test_a_json_we_do_not_understand_accuses_nobody(game: Game, about: str) -> None:
    game.pictures("units/kran/walk_color.png", "units/kran/idle_color.png")
    game.write("units/kran/kran.json", about if '"sheets"' in about else "")
    assert game.of(Reason.INCOMPLETE) == []


def test_a_sprite_beside_others_and_its_description_out_of_reach(game: Game) -> None:
    game.pictures("bau/hof_work_color.png", "bau/hof_color.png")
    game.write("bau/hof_work.json", sprite(work=["color", "glow"]))
    game.write("bau/hof.json", '{"passes": ["color", "team"], "sheets": {"idle": {}}}')
    wanted = {"bau/hof_work_glow.png", "bau/hof_team.png"}
    assert set(missing(game.of(Reason.INCOMPLETE))) == wanted
    # Aus einem dazugenommenen Ordner steht sie nicht bei den Texten des Projekts.
    game.pictures(".kunst/hof/walk_color.png")
    game.write(".kunst/hof/hof.json", sprite(walk=["color", "glow"]))
    found = missing(game.of(Reason.INCOMPLETE, Order(added=(".kunst",))))
    assert set(found) == wanted | {".kunst/hof/walk_glow.png"}


def test_files_that_are_named_but_missing(game: Game) -> None:
    game.pictures("spiel/assets/klick.ogg", "spiel/assets/kran.png", ".bau/karte.png")
    game.write(
        "spiel/ton.gd",
        "\n".join(
            [
                'load("res://assets/klick.ogg")\nplay("KLICK.ogg")\nplay("funk.ogg")',
                'load("res://assets/weg.png")\nload("res://assets/%s.ogg" % id)',
                '# play("frueher.ogg")\nsave("bericht.png")\nid + "_laut.ogg"',
                'get("https://hafen.example/a.ogg")\nopen("user://aufnahme.wav")',
                'play("klick.ogg")  # früher "alt.ogg"\nplay("klick.ogg") // "uralt.ogg"',
                'say(" # ") /* laut */; play("horn.ogg")',
            ]
        ),
    )
    game.write(
        "spiel/daten/dinge.json",
        r'{"a": "..\\assets\\kran.png", "b": "./fehlt/tor.png", "c": "D:/x/y.png", "d": "a.txt"}',
    )
    game.write("spiel/mehr.py", 'PLAY = "funk.ogg"')
    game.write("ideen.md", "- `alarm.ogg` brauchen wir später\n- `res://weg.png` ist weg")
    game.write("karte.json", '["res://.bau/karte.png"]')
    assert missing(game.of(Reason.INCOMPLETE)) == {
        "funk.ogg": ("spiel/mehr.py", "spiel/ton.gd"),
        "horn.ogg": ("spiel/ton.gd",),
        "assets/weg.png": ("spiel/ton.gd",),
        "fehlt/tor.png": ("spiel/daten/dinge.json",),
    }


def test_a_missing_picture_is_said_only_once(game: Game) -> None:
    game.pictures("units/kran/walk_color.png")
    about = {"sheets": {"walk": {"passes": ["color", "glow"]}}, "bilder": ["walk_glow.png"]}
    game.write("units/kran/kran.json", json.dumps(about))
    assert len(game.of(Reason.INCOMPLETE)) == 1


def test_in_a_very_long_line_nothing_hangs() -> None:
    text = "/* " + '"ton.ogg", ' * 1000
    assert references("a.js", text) == {"ton.ogg"}


@pytest.mark.parametrize("cell", ["A", "A_", "A-", "ä", "-", "AAAAAAAB/"])
def test_a_scene_full_of_map_data_nothing_hangs(cell: str) -> None:
    """Godot schreibt eine Karte als Base64 in die Szene. Mit der Länge im Quadrat gerechnet,
    dauerten diese hier zusammen über eine Stunde."""
    data = cell * (300_000 // len(cell))
    text = f'tile_map_data = PackedByteArray("{data}")\nload("%s_work" % id)\nplay("kran-arm")'
    mentions = Mentions(["kran-arm_work", "bagger_work"])
    mentions.read("karte.tscn", text)
    assert mentions.knows("kran-arm_work")
    assert not mentions.knows("bagger_work")


def test_foreign_material_without_a_source(game: Game) -> None:
    game.pictures("klang/wind.ogg", "klang/klick.ogg", "klang/mg_1.ogg", "klang/mg_2.ogg")
    game.pictures("klang/kasten.png", "units/kran.png", "musik/a.ogg", "musik/b.ogg", "text/x.ogg")
    assert game.of(Reason.UNCREDITED) == []
    game.write("CREDITS.md", "- `wind.ogg`: Mira Sand, CC0\n- mg_*.ogg: Klangkiste\n- `musik/`: X")
    assert [each.paths for each in game.of(Reason.UNCREDITED)] == [("klang/klick.ogg",)]


def test_a_huge_or_vanished_text(game: Game, monkeypatch: pytest.MonkeyPatch) -> None:
    game.pictures("kran.png")
    game.write("a.gd", "x" * 50)
    game.write("b.gd", 'load("kran")')
    game.write("CREDITS.md", "")
    monkeypatch.setattr(tidying, "LARGEST_TEXT", 40)
    survey = game.look()
    assert (survey.complete, survey.findings) == (False, ())

    def refuse(path: Path) -> BinaryIO:
        if path.suffix == ".gd":
            raise PermissionError
        return path.open("rb")

    game.media = ProjectMedia(game.folder, refuse, there, with_git=False)
    game.tidying = Tidying(Browsing(lambda _: game.media, PillowPreviews(None), measure))
    assert not game.look().has_code


class Breaking(FileIO):
    def read(self, size: int | None = -1, /) -> bytes:
        raise OSError


def test_a_drive_that_breaks_while_comparing(game: Game) -> None:
    put(game.folder, "a.png", "b.png", "c.png", data=b"gleich")

    def broken(path: Path) -> BinaryIO:
        return cast("BinaryIO", Breaking(path)) if path.name == "a.png" else path.open("rb")

    game.media = ProjectMedia(game.folder, broken, there, with_git=False)
    game.tidying = Tidying(Browsing(lambda _: game.media, PillowPreviews(None), measure))
    [found] = game.of(Reason.TWICE)
    assert found.paths == ("b.png", "c.png")


def test_a_finding_that_is_fine_is_known_by_its_files(game: Game) -> None:
    game.pictures("alt.png")
    game.write("spiel.gd", 'play("funk.ogg")')
    place = str(game.folder)
    old, lost = game.look().findings
    assert (old.key, lost.key) == ("unbenutzt:alt.png", "unvollstaendig:funk.ogg")
    assert game.tidying.key(place, Order(), old.id) == old.key
    order = Order().settle(old.key).settle(lost.key).settle(old.key)
    assert order.settled == (lost.key, old.key)
    assert media_from(media_as_json(order)["mediathek"]) == order
    assert order.unsettle(lost.key).unsettle(old.key) == Order()
    # Auch nach einem Neustart weiß das Büro, was in Ordnung war, und sonst nichts.
    game.tidying = Tidying(Browsing(lambda _: game.media, PillowPreviews(None), measure))
    assert game.tidying.key(place, order, old.id) == old.key
    with pytest.raises(UnknownMediumError):
        game.tidying.key(place, Order(), old.id)


def test_nothing_to_ask_about() -> None:
    mentions = Mentions([])
    mentions.read("a.gd", 'load("%s_work")')
    assert not mentions.knows("kran")
