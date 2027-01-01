"""Die Ansicht „Einstellungen“ über echtes HTTP, mit der echten Datei und mit der Vorführung."""

import html
import json
import re
import subprocess
import time
from collections.abc import Callable, Generator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Event
from typing import Any

import httpx2
import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.history import What
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_settings import DemoAutostart
from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_version import own_version
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.catching import OfficeCatching
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.merging import OfficeMerging, Stop
from officorama.buero.domain.offices import with_copy
from officorama.buero.domain.overlaps import SHARED_FILES
from officorama.buero.domain.readings import Condition
from officorama.buero.domain.templates import Template
from officorama.buero.ports.sources import Sources
from officorama.mediathek.domain.order import Order
from officorama.shared.office import office_id
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.models import ModelChoice
from officorama.team.domain.team import Job
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.proposing import proposing
from tests.unit.test_app import HEADERS, running
from tests.unit.test_evening_web import until
from tests.unit.test_safety_web import Pc
from tests.unit.test_wire import differences, example

QUICK = Pace(publish=0.01, dispatch=0.01)


class View:
    """Ein Fenster mit offenen Einstellungen."""

    def __init__(self, client: httpx2.Client) -> None:
        self.client = client
        self.page = client.get("/").text
        [token] = re.findall(r'name="kennzeichen" content="([^"]+)"', self.page)
        self.headers = HEADERS | {"X-Officorama-Kennzeichen": token}

    @property
    def first(self) -> Any:
        """Was die Seite gleich beim Laden weiß."""
        [content] = re.findall(r'name="einstellungen" content="([^"]*)"', self.client.get("/").text)
        return json.loads(html.unescape(content))

    def look(self) -> Any:
        return self.client.get("/api/einstellungen").json()

    def rows(self, office: str | None = None) -> dict[str, Any]:
        look = self.look()
        found = look["allgemein"] + look["daten"] + look["ueber"]
        if office:
            [found] = [each["einstellungen"] for each in look["bueros"] if each["id"] == office]
        return {row["schluessel"]: row for row in found}

    def post(self, path: str, body: object) -> httpx2.Response:
        return self.client.post(f"/api/{path}", json=body, headers=self.headers)

    def choose(self, key: str, value: object, office: str | None = None) -> tuple[int, Any]:
        where = f"bueros/{office}/einstellungen" if office else "einstellungen"
        answer = self.post(f"{where}/{key}", {"wert": value})
        return answer.status_code, answer.json().get("detail")

    def exported(self) -> Any:
        return self.client.get("/api/einstellungen/datei").json()

    def read_in(self, content: object) -> tuple[int, Any]:
        answer = self.post("einstellungen/einlesen", content)
        return answer.status_code, answer.json()


@contextmanager
def view_of(sources: Sources) -> Generator[View]:
    with running(Building(sources, lambda: NOON, QUICK)) as (client, _, _):
        yield View(client)


class Desktop:
    """Der eigene Ordner und ein echtes Büro; mit Windows startet es nur zum Schein."""

    def __init__(self, folder: Path) -> None:
        self.pc = Pc(folder)
        self.file = self.pc.home / "einstellungen.json"
        self.autostart = DemoAutostart()

    def sources(self) -> Sources:
        attachments = OfficeFolders(
            self.pc.settings, self.pc.folders, proposing(), lambda: (), None
        )
        return replace(
            FakeWorld().sources(),
            offices=self.pc.offices,
            attachments=attachments,
            guard=self.pc.guard,
            safety=self.pc.source,
            language=self.pc.language,
            settings=self.pc.settings,
            autostart=self.autostart,
            version=lambda: "v1.2.3",
        )

    def saved(self) -> Any:
        return json.loads(self.file.read_text(encoding="utf-8"))


@pytest.fixture
def desktop(tmp_path: Path) -> Desktop:
    return Desktop(tmp_path)


def test_everything_in_one_place(desktop: Desktop) -> None:
    with view_of(desktop.sources()) as view:
        look = view.look()
        wanted = example("/api/einstellungen")
        [row] = wanted["allgemein"]
        [office] = look["bueros"]
        assert (look.keys(), office.keys()) == (wanted.keys(), wanted["bueros"][0].keys())
        for each in (*look["allgemein"], *look["daten"], *look["ueber"], *office["einstellungen"]):
            # Der Wert hat je Art einen anderen Typ.
            assert list(differences(row, each | {"wert": False, "voreinstellung": False})) == []
        assert (look["gesperrt"], look["version"]) == (None, "v1.2.3")
        assert look["datei"] == str(desktop.file)
        rows = view.rows()
        assert rows["helligkeit"]["wert"] == rows["helligkeit"]["voreinstellung"] == "system"
        assert rows["aufbewahrung"]["grenzen"] == {"von": 7, "bis": 365, "einheit": "Tage"}
        assert rows["wiederherstellen"]["ansicht"] == "backups"
        assert rows["wiederherstellen"]["neu"] is None
        assert str(desktop.pc.home / "sicherungen") in rows["sicherungen"]["hinweis"]
        assert not any(
            row["abweichend"] for row in (*rows.values(), *view.rows(desktop.pc.id).values())
        )


def test_changing_and_back(desktop: Desktop) -> None:
    with view_of(desktop.sources()) as view:
        assert view.first == {
            "aenderung": 0, "sprache": "de", "helligkeit": "system", "bewegung": True,
            "ton": False, "lautstaerke": 70, "mitteilungen": False, "umzug": True,
        }  # fmt: skip
        for key, value in {"helligkeit": "dunkel", "bewegung": False, "aufbewahrung": 90}.items():
            assert view.choose(key, value) == (200, None)
            assert view.rows()[key]["abweichend"]
        assert desktop.saved().items() >= {"bewegung": False, "aufbewahrung": 90}.items()
        first = view.first
        assert (first["helligkeit"], first["bewegung"], first["aenderung"]) == ("dunkel", False, 3)
        shown = view.client.get("/api/stand").json()["einstellungen"]
        assert list(differences(example()["einstellungen"], shown)) == []
        assert shown == {key: value for key, value in first.items() if key != "umzug"}
        assert view.choose("bewegung", None) == (200, None)
        assert "bewegung" not in desktop.saved()
        assert not view.rows()["bewegung"]["abweichend"]


def test_what_is_chosen_elsewhere_reaches_open_settings(desktop: Desktop) -> None:
    settings, office = desktop.pc.settings, desktop.pc.id
    with view_of(desktop.sources()) as view:
        for count, change in enumerate(
            (
                lambda: settings.keep_in_background(False),
                lambda: settings.keep_backup_folder(str(desktop.pc.drive)),
                lambda: settings.change_offices(lambda all_: with_copy(all_, office, True)),
            ),
            start=1,
        ):
            change()
            while (now := view.first["aenderung"]) < count:
                time.sleep(0.005)
            assert now == count
        assert view.rows()["terminals"]["wert"] == "mit_fenster"
        assert view.rows(office)["kopie_ins_projekt"]["wert"] is True


def test_nobody_hears_of_a_change_before_it_holds(desktop: Desktop) -> None:
    begun, go_on = Event(), Event()

    class Slow(DemoAutostart):
        def turn(self, on: bool) -> None:
            begun.set()
            assert go_on.wait(10)
            super().turn(on)

    desktop.autostart = Slow()
    with view_of(desktop.sources()) as view, ThreadPoolExecutor(1) as pool:
        content = FILE | {"allgemein": {"ton": True, "autostart": True}}
        answer = pool.submit(view.read_in, content)
        assert begun.wait(10)
        assert desktop.saved()["ton"] is True
        time.sleep(0.1)  # Zehn Takte: Der Ton ist gespeichert, aber noch weiß es niemand.
        assert view.first["aenderung"] == 0
        go_on.set()
        assert answer.result() == (200, {"ausgelassen": []})
        time.sleep(0.05)
        assert (view.first["ton"], view.first["aenderung"]) == (True, 1)


def test_language_and_autostart_do_more_than_being_saved(desktop: Desktop) -> None:
    with view_of(desktop.sources()) as view:
        assert view.choose("autostart", True) == (200, None)
        assert desktop.autostart.on()
        assert view.rows()["autostart"]["abweichend"]
        assert "autostart" not in desktop.saved()
        assert view.choose("autostart", None) == (200, None)
        assert not desktop.autostart.on()
        assert view.choose("sprache", "en") == (200, None)
        rows = view.rows()
        assert (rows["ton"]["name"], rows["sprache"]["abweichend"]) == ("Sound", True)
        # Der andere Weg, über die Leiste, zählt genauso.
        before = view.first["aenderung"]
        assert view.post("sprache", {"sprache": "de"}).status_code == 200
        assert view.first["aenderung"] > before
        assert view.first["sprache"] == "de"


def test_the_folder_for_backups(desktop: Desktop, tmp_path: Path) -> None:
    with view_of(desktop.sources()) as view:
        assert view.choose("sicherungen", str(tmp_path / "fehlt"))[0] == 422
        drive = str(desktop.pc.drive)
        assert view.choose("sicherungen", drive) == (200, None)
        row = view.rows()["sicherungen"]
        assert (row["wert"], row["abweichend"]) == (drive, True)
        assert view.choose("sicherungen", None) == (200, None)
        assert view.rows()["sicherungen"]["wert"] is None


def test_an_office_changes_at_once(desktop: Desktop) -> None:
    office = desktop.pc.id
    with view_of(desktop.sources()) as view:
        wanted: Mapping[str, object] = {
            "name": "Kai",
            "wandfarbe": "ton",
            "modell": "sonnet",
            "aufwand": "low",
            "nach_der_karte": "von_selbst",
            "ohne_neustart_unter": 120,
            "zustellen": True,
            "zustellen_zugleich": 2,
            "zustellen_bis_woche": 80,
            "gemeinsame_dateien": ["docs/"],
        }
        for key, value in wanted.items():
            assert view.choose(key, value, office) == (200, None)
        rows = view.rows(office)
        assert {key: rows[key]["wert"] for key in wanted} == wanted
        assert {key for key, row in rows.items() if row["abweichend"]} == wanted.keys() - {
            "wandfarbe"
        }
        [saved] = desktop.saved()["bueros"]
        assert saved["nach_der_karte"] == {"art": "von_selbst", "unter": 120_000}
        assert saved["zustellen"] == {"an": True, "zugleich": 2, "woche": 80}
        assert view.choose("zustellen_zugleich", 21, office)[0] == 422
        assert view.choose("nach_der_karte", "immer", office)[0] == 422
        assert view.choose("ohne_neustart_unter", 1001, office)[0] == 422
        for key in wanted.keys() - {"wandfarbe"}:
            assert view.choose(key, None, office) == (200, None)
        rows = view.rows(office)
        assert rows["name"]["wert"] == "Hafen"
        assert rows["gemeinsame_dateien"]["wert"] == list(SHARED_FILES)
        assert desktop.saved()["bueros"] == [
            {"ordner": str(desktop.pc.project), "name": "Hafen", "wandfarbe": "ton"}
        ]
        # Eine Wand hat keine Voreinstellung.
        assert view.choose("wandfarbe", None, office)[0] == 422
        assert view.choose("modell", "claude-opus-5", office) == (200, None)
        options = [option["wert"] for option in view.rows(office)["modell"]["auswahl"]]
        assert options[-1] == "claude-opus-5"
        assert view.choose("modell", "gpt", office)[0] == 422
        assert view.choose("name", "", office) == (200, None)
        assert view.rows(office)["name"]["wert"] == "Hafen"


def test_cards_go_out_as_soon_as_it_is_chosen_here(desktop: Desktop) -> None:
    pc, world, post = desktop.pc, FakeWorld(), FakeMailboxes()
    post.reports("k-a")
    free, since = Condition.FREE, NOON - timedelta(hours=1)
    kran = person("a", pc.id, role="Spiel", condition=free, since=since, mailbox="k-a")
    world.people.answer = (kran,)
    board = Board(pc.store, lambda: NOON)
    draft = Draft(Texts("Kran"), Column.NEXT, meant_for=Meant("Spiel"))
    number = board.create(pc.id, draft, USER)
    sources = replace(
        desktop.sources(),
        people=world.people,
        boards=OfficeBoards(Counting(pc.store), lambda: NOON),
        board=board,
        delivering=Delivering(pc.store, lambda: NOON),
        controls=Steering(post, FakeEnclosures(), lambda: NOON, lambda: "geheim"),
    )

    def last() -> What:
        return board.card(pc.id, number).entries[-1].what

    def until(there: Callable[[], bool]) -> None:
        end = time.monotonic() + 8
        while not there():
            assert time.monotonic() < end
            time.sleep(0.01)

    with view_of(sources) as view:
        assert view.choose("zustellen", True, pc.id) == (200, None)
        until(lambda: last() is What.DELIVERED)
        # Noch hat es niemand gelesen: Wer ausschaltet, bekommt die Karte gleich zurück.
        assert view.choose("zustellen", False, pc.id) == (200, None)
        assert last() is not What.DELIVERED
        view.post(f"bueros/{pc.id}/zustellen", {"an": True})
        evening = {"text": "Mach fertig.", "text_leitung": "Führ zusammen.", "nach_hause": False}
        view.post(f"bueros/{pc.id}/feierabend", {"personen": ["a"], "minuten": 30} | evening)
        until(lambda: view.rows(pc.id)["zustellen"]["hinweis"] is not None)
        assert "Feierabend" in view.rows(pc.id)["zustellen"]["hinweis"]
        # Neu eingeschaltet wartet es nicht mehr auf den nächsten Morgen, eine Grenze ändert nichts.
        assert view.choose("zustellen_zugleich", 3, pc.id) == (200, None)
        assert view.rows(pc.id)["zustellen"]["hinweis"]
        view.choose("zustellen", False, pc.id)
        view.choose("zustellen", True, pc.id)
        assert view.rows(pc.id)["zustellen"]["hinweis"] is None
    assert pc.settings.offices()[0].dispatch == OfficeDispatch(True, 3)


def test_a_check_and_its_limit_are_kept(desktop: Desktop) -> None:
    office = desktop.pc.id
    with view_of(desktop.sources()) as view:
        for key, value, code in (
            ("pruefbefehl", " scripts/pruefen.cmd ", 200),
            ("pruefbefehl_minuten", 25, 200),
            ("pruefbefehl_minuten", 0, 422),
            ("pruefbefehl_minuten", 121, 422),
        ):
            assert view.choose(key, value, office)[0] == code
        assert view.rows(office)["pruefbefehl"]["wert"] == "scripts/pruefen.cmd"
    [row] = desktop.saved()["bueros"]
    assert row["zusammenfuehren"] == {
        "pruefbefehl": "scripts/pruefen.cmd",
        "minuten": 25,
        "von_selbst": False,
    }


def test_merging_by_itself_needs_a_check_and_ends_with_it(desktop: Desktop) -> None:
    office, key = desktop.pc.id, "von_selbst_zusammenfuehren"

    def kept() -> OfficeMerging:
        """Wie nach einem Neustart: neu aus der Datei gelesen."""
        return desktop.pc.settings.offices()[0].merging

    sources = desktop.sources()
    assert sources.attachments
    with view_of(sources) as view:
        code, why = view.choose(key, True, office)
        assert (code, why) == (
            422,
            "Trag zuerst einen Prüfbefehl ein: Ohne ihn sieht niemand nach, ob danach noch alles"
            " läuft.",
        )
        view.choose("pruefbefehl", "make", office)
        assert view.choose(key, True, office) == (200, None)
        assert view.rows(office)[key]["hinweis"] is None
    sources.attachments.change(
        office, lambda own: replace(own, merging=own.merging.stopping(Stop.MAIN_RED, 4))
    )
    with view_of(sources) as view:
        assert "Hält gerade an" in view.rows(office)[key]["hinweis"]
        assert kept() == OfficeMerging("make", alone=True, stop=Stop.MAIN_RED, stopped_at=4)
        view.choose("pruefbefehl", "", office)
        assert kept() == OfficeMerging()
        assert view.rows(office)[key]["wert"] is False


def test_how_the_team_keeps_up_with_the_main_branch_is_kept(desktop: Desktop) -> None:
    office = desktop.pc.id
    with view_of(desktop.sources()) as view:
        rows = view.rows(office)
        assert rows["hauptbranch_hinweise"]["wert"] is True
        assert rows["aufholen_ab"]["wert"] == 30
        for key, value, code in (
            ("hauptbranch_hinweise", False, 200),
            ("aufholen_ab", 12, 200),
            ("aufholen_ab", 0, 422),
            ("aufholen_ab", 1001, 422),
        ):
            assert view.choose(key, value, office)[0] == code
    [row] = desktop.saved()["bueros"]
    assert row["hauptbranch"] == {"hinweise": False, "aufholen_ab": 12}
    assert desktop.pc.settings.offices()[0].catching == OfficeCatching(False, 12)


def test_own_models_of_a_role_are_named(desktop: Desktop) -> None:
    [row] = desktop.saved()["bueros"]
    models = {"rollen": {"Spiel": {"modell": "haiku", "aufwand": "low"}}}
    desktop.file.write_text(json.dumps({"bueros": [row | {"modelle": models}]}), encoding="utf-8")
    with view_of(desktop.sources()) as view:
        assert "Spiel (haiku, low)" in view.rows(desktop.pc.id)["modell"]["hinweis"]
        # Wer eine eigene Wahl hat, behält sie, solange sie sich unterscheidet.
        view.choose("modell", "sonnet", desktop.pc.id)
        assert desktop.saved()["bueros"][0]["modelle"]["rollen"] == models["rollen"]


def test_the_copy_in_the_project(desktop: Desktop) -> None:
    office = desktop.pc.id
    with view_of(desktop.sources()) as view:
        assert view.choose("kopie_ins_projekt", True, office) == (200, None)
        assert desktop.pc.paper.is_file()
        assert view.rows(office)["kopie_ins_projekt"]["abweichend"]
        assert view.choose("kopie_ins_projekt", None, office) == (200, None)
        desktop.pc.paper.write_text("# Meins\n", encoding="utf-8")
        assert view.choose("kopie_ins_projekt", True, office)[0] == 503
        assert not view.rows(office)["kopie_ins_projekt"]["wert"]


def test_the_folder_of_the_office_is_gone(desktop: Desktop) -> None:
    desktop.pc.project.rmdir()
    with view_of(desktop.sources()) as view:
        while view.client.get("/api/stand").json()["bueros"][0]["gefunden"]:
            time.sleep(0.005)
        assert view.choose("kopie_ins_projekt", True, desktop.pc.id)[0] == 409


def test_without_a_memory_for_the_language_it_stays(desktop: Desktop) -> None:
    with view_of(replace(desktop.sources(), language=None)) as view:
        assert view.choose("sprache", "en") == (200, None)
        assert view.first["sprache"] == "de"


def test_the_switch_for_the_language_names_its_change_too(desktop: Desktop) -> None:
    """Sonst drehte ein Stand, der noch vor dem Klick hinausging, die Wahl kurz zurück."""
    with view_of(desktop.sources()) as view:
        for language in ("en", "de"):
            before = view.first["aenderung"]
            answer = view.post("sprache", {"sprache": language})
            assert answer.status_code == 200
            assert answer.json()["aenderung"] > before
            now = view.client.get("/api/stand").json()["einstellungen"]
            assert now["sprache"] == language
            assert now["aenderung"] >= answer.json()["aenderung"]


@pytest.mark.parametrize(
    ("key", "value", "status"),
    [
        ("gibt es nicht", 1, 404),
        ("wiederherstellen", 1, 404),
        ("aufbewahrung", 6, 422),
        ("aufbewahrung", 366, 422),
        ("ton", "laut", 422),
    ],
)
def test_refused_values_change_nothing(
    desktop: Desktop, key: str, value: object, status: int
) -> None:
    with view_of(desktop.sources()) as view:
        before = desktop.saved()
        code, why = view.choose(key, value)
        assert (code, why[-1]) == (status, ".")
        assert view.first["aenderung"] == 0
    assert desktop.saved() == before


def test_refused_for_an_office(desktop: Desktop) -> None:
    with view_of(desktop.sources()) as view:
        assert view.choose("name", "x" * 81, desktop.pc.id)[0] == 422
        assert view.choose("rollen", "x", desktop.pc.id)[0] == 404
        assert view.choose("ton", True, desktop.pc.id)[0] == 404
        assert view.choose("name", "Kai", "gibt-es-nicht")[0] == 404


def test_a_newer_file_is_shown_and_left_alone(desktop: Desktop) -> None:
    content = json.dumps(desktop.saved() | {"fassung": 2, "ton": True})
    desktop.file.write_text(content, encoding="utf-8")
    with view_of(desktop.sources()) as view:
        look = view.look()
        assert "neueres" in look["gesperrt"]
        assert len(look["bueros"]) == 1
        assert view.first["ton"] is True
        assert view.choose("ton", False)[0] == 503
        assert view.choose("name", "Kai", desktop.pc.id)[0] == 503
        assert view.read_in(FILE)[0] == 503
    assert desktop.file.read_text(encoding="utf-8") == content


def test_a_file_edited_by_hand_and_broken(desktop: Desktop) -> None:
    with view_of(desktop.sources()) as view:
        desktop.file.write_text("{", encoding="utf-8")
        look = view.look()
        assert look["gesperrt"]
        assert [office["name"] for office in look["bueros"]] == ["Hafen"]
        assert view.client.get("/api/einstellungen/datei").status_code == 503
        desktop.file.write_text('{"ton": true}', encoding="utf-8")
        assert view.first["ton"] is True  # Beim nächsten Laden der Seite.
    assert desktop.file.read_text(encoding="utf-8") == '{"ton": true}'


def test_a_full_disk(desktop: Desktop, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_: object) -> None:
        raise OSError

    with view_of(desktop.sources()) as view:
        monkeypatch.setattr("officorama.buero.adapters.own_files.os.replace", full)
        assert view.choose("ton", True)[0] == 503
        assert view.first["ton"] is False


FILE: dict[str, object] = {
    "officorama": "einstellungen",
    "fassung": 1,
    "allgemein": {},
    "bueros": [],
}


def test_taking_everything_to_a_new_pc(desktop: Desktop, tmp_path: Path) -> None:
    [row] = desktop.saved()["bueros"]
    rich = row | {
        "modelle": {"alle": {"modell": "sonnet", "aufwand": "low"}},
        "rollen": {"eigene": [{"rolle": "Ton", "aufgabe": "Klänge"}]},
        "vorlagen": [
            {
                "name": "Nachtprobe",
                "rolle": "Tester",
                "mit": {"modell": "sonnet", "aufwand": "medium"},
                "auftrag": "Prüf die Nacht.",
            }
        ],
        "nach_der_karte": {"art": "aus", "unter": 40_000},
        "mediathek": {"namen": {"assets/units": "Einheiten"}},
        "kopie_ins_projekt": True,
        "geheim": "nur hier",
    }
    content = {"ton": True, "zugang": {"schluessel": "geheim"}, "bueros": [rich]}
    desktop.file.write_text(json.dumps(content), encoding="utf-8")
    with view_of(desktop.sources()) as view:
        answer = view.client.get("/api/einstellungen/datei")
        assert "officorama-einstellungen.json" in answer.headers["content-disposition"]
        taken = answer.json()
    assert "geheim" not in answer.text
    assert "kopie_ins_projekt" not in answer.text
    assert "wiederherstellen" not in taken["allgemein"]
    assert (taken["officorama"], "teambuero" in taken) == ("einstellungen", False)
    assert (taken["allgemein"]["ton"], taken["allgemein"]["autostart"]) == (True, False)

    other = tmp_path / "neuer PC"
    other.mkdir()
    new = Desktop(other)
    new.pc.settings.change_offices(lambda _: ())
    with view_of(new.sources()) as view:
        assert view.read_in(taken) == (200, {"ausgelassen": []})
        saved = new.saved()
        assert saved["ton"] is True
        [office] = saved["bueros"]
        assert office == {key: rich[key] for key in office}
        assert office.keys() == {
            "ordner",
            "name",
            "wandfarbe",
            "modelle",
            "rollen",
            "vorlagen",
            "nach_der_karte",
            "mediathek",
        }
        # Zweimal ist wie einmal.
        assert view.read_in(taken) == (200, {"ausgelassen": []})
        assert new.saved() == saved
        assert view.first["ton"] is True


def test_a_file_from_before_the_renaming_is_still_read(desktop: Desktop) -> None:
    old = {("teambuero" if key == "officorama" else key): each for key, each in FILE.items()}
    old |= {"allgemein": {"ton": True}}
    with view_of(desktop.sources()) as view:
        assert view.read_in(old) == (200, {"ausgelassen": []})
        assert view.first["ton"] is True


def test_who_decides_after_a_meeting_is_at_the_board_once_a_file_is_read_in(
    desktop: Desktop,
) -> None:
    office, store = desktop.pc.id, BoardFile(desktop.file.parent)
    board = Board(store, lambda: NOON)
    board.create(office, Draft(Texts("Kran")), USER)
    boards = OfficeBoards(Counting(store), lambda: NOON)
    [row] = desktop.saved()["bueros"]

    def lead_decides() -> bool:
        return board.numbers.look(office).lead_decides

    with view_of(replace(desktop.sources(), board=board, boards=boards)) as view:
        for who in ("leitung", "nutzer"):
            assert view.read_in(FILE | {"bueros": [row | {"meeting_entscheidet": who}]})[0] == 200
            wanted = who == "leitung"
            assert until(lead_decides, wanted.__eq__) is wanted
        assert view.choose("meeting_entscheidet", "leitung", office) == (200, None)
        assert lead_decides()


def test_reading_in_keeps_what_the_file_does_not_say(desktop: Desktop, tmp_path: Path) -> None:
    pc = desktop.pc
    own = OfficeRoles(own=(Job("Ton", ""),))
    night = Template("Nacht", "Test", ModelChoice("haiku", "low"), "Prüf die Nacht.")
    here = {"roles": own, "templates": (night,), "media": Order(hidden=("output",))}
    pc.settings.change_offices(lambda all_: tuple(replace(each, **here) for each in all_))
    (tower := tmp_path / "Turm").mkdir()
    rows = [
        {"ordner": str(pc.project), "name": "Kai", "rollen": {"ausgeblendet": ["Ton"]}},
        {"ordner": str(tower), "name": "Turm", "rollen": {"eigene": [{"rolle": "Wache"}]}},
        {"ordner": str(tmp_path / "weg"), "name": "Weg"},
    ]
    values = {
        "bewegung": False,
        "ton": None,
        "aufbewahrung": 3,
        "sicherungen": str(tmp_path / "fehlt"),
        "autostart": True,
        "sprache": "en",
        "spaeter": 1,
    }
    with view_of(desktop.sources()) as view:
        assert view.choose("aufbewahrung", 90) == (200, None)
        code, answer = view.read_in(FILE | {"allgemein": values, "bueros": rows})
        assert code == 200
        # Die Antwort spricht schon Englisch, denn auch das stand in der Datei.
        left = {each["was"]: each["warum"] for each in answer["ausgelassen"]}
        assert left.keys() == {"spaeter", "Weg", "Keep backups", "Backup folder"}
        assert all(why.endswith(".") for why in left.values())
        assert desktop.autostart.on()
    saved = desktop.saved()
    assert (saved["bewegung"], saved["aufbewahrung"], saved["sprache"]) == (False, 90, "en")
    harbour, new = pc.settings.offices()
    assert (harbour.name, harbour.roles) == ("Kai", own)
    assert (harbour.templates, harbour.media.hidden) == ((night,), ("output",))
    assert (new.id, [job.role for job in new.roles.own]) == (office_id(str(tower)), ["Wache"])


def test_what_can_only_fail_later_is_named(desktop: Desktop) -> None:
    class Stubborn(DemoAutostart):
        def turn(self, on: bool) -> None:
            raise OSError

    desktop.autostart = Stubborn()
    with view_of(desktop.sources()) as view:
        code, answer = view.read_in(FILE | {"allgemein": {"autostart": True, "ton": True}})
        assert (code, [each["was"] for each in answer["ausgelassen"]]) == (
            200,
            ["Mit Windows starten"],
        )
        assert view.first["ton"] is True


@pytest.mark.parametrize(
    "content",
    [
        {},
        FILE | {"officorama": "board"},
        FILE | {"allgemein": 5},
        FILE | {"fassung": 2},
        FILE | {"fassung": None},
        FILE | {"bueros": 5},
        FILE | {"allgemein": {"ton": True}, "bueros": [{"name": "ohne Ordner"}]},
    ],
)
def test_another_file_changes_nothing(desktop: Desktop, content: object) -> None:
    with view_of(desktop.sources()) as view:
        before = desktop.saved()
        code, answer = view.read_in(content)
        assert (code, answer["detail"][-1]) == (422, ".")
    assert desktop.saved() == before


def test_the_demo_remembers_until_it_ends() -> None:
    with running(Building(*demo(standing_at=62), QUICK)) as (client, _, _):
        view = View(client)
        assert view.first["umzug"] is False
        look = view.look()
        assert (look["datei"], look["version"], look["gesperrt"]) == (None, "Vorführung", None)
        assert view.choose("terminals", "mit_fenster") == (200, None)
        assert view.choose("autostart", True) == (200, None)
        assert {key for key, row in view.rows().items() if row["abweichend"]} == {
            "terminals",
            "autostart",
        }
        assert view.choose("terminals", None) == (200, None)
        assert view.choose("sprache", "en") == (200, None)
        office = look["bueros"][0]["id"]
        assert view.choose("name", "Kai", office) == (200, None)
        taken = view.exported()
        assert taken["bueros"][0]["name"] == "Kai"
        taken["bueros"][0]["name"] = "Mole"
        assert view.read_in(taken) == (200, {"ausgelassen": []})
        assert view.look()["bueros"][0]["name"] == "Mole"


def test_without_settings_the_page_still_opens() -> None:
    with view_of(FakeWorld().sources()) as view:
        assert view.first == {}
        assert view.client.get("/api/stand").json()["einstellungen"] is None
        assert view.client.get("/api/einstellungen").status_code == 404
    with running(Building(not_connected(), lambda: NOON, QUICK)) as (client, _, _):
        assert View(client).first == {}


def test_the_version_comes_from_git(tmp_path: Path) -> None:
    assert own_version(tmp_path / "fehlt") == ""

    def git(*arguments: str) -> None:
        name = ("-c", "user.name=Test", "-c", "user.email=test@example.org")
        subprocess.run(["git", "-C", str(tmp_path), *name, *arguments], check=True)

    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "Anfang")
    git("tag", "v0.7.0")
    assert own_version(tmp_path) == "v0.7.0"
