"""Rollen später ändern, über echtes HTTP: mit echten Dateien, Einstellungen und Board."""

import json
import sqlite3
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.project_teams import ProjectTeams
from officorama.buero.application.building import Building
from officorama.buero.application.rolebook import RoleBook
from officorama.buero.domain.readings import Condition
from officorama.shared.language import Language
from officorama.shared.office import office_id
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.adapters.project_ground import ProjectGround
from officorama.team.application.following import SELDOM, TeamFollower
from officorama.team.application.founding import Founder
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeMailboxes
from tests.unit.proposing import proposing
from tests.unit.test_app import HEADERS, Office, running

PROCEDURE = """# Ablauf

| Rolle | Aufgabe | Übergabe |
|---|---|---|
| Leitung | verteilt | docs/leitung/ |
| Spiel | baut | docs/spiel/ |
"""


class Site:
    """Ein Projekt auf der Platte und das Büro dazu, das sich neu starten lässt."""

    def __init__(self, folder: Path) -> None:
        self.own = folder / "eigenes"
        self.project = folder / "Häfen" / "Mein Hafen"
        self.project.mkdir(parents=True)
        self.id = office_id(str(self.project))
        self.world = FakeWorld()
        self.world.people.answer = ()
        self.now = NOON
        self.board = Board(BoardFile(self.own), lambda: NOON)
        self.office: Office

    def with_team(self) -> Path:
        file = self.project / "docs" / "team" / "ABLAUF.md"
        file.parent.mkdir(parents=True)
        file.write_text(PROCEDURE, encoding="utf-8")
        return file

    @contextmanager
    def open(self, look: float = 60) -> Generator[None]:
        """`look`: nach wie vielen Sekunden das Büro die Team-Dateien und seine Einstellungen von
        selbst ansieht."""
        settings, folders = Settings(self.own), Folders()
        proposed = proposing()
        offices = AttachedOffices(settings, folders, proposed)
        attachments = OfficeFolders(
            settings, folders, proposed, lambda: (), None, lambda _: Language.GERMAN
        )
        attachments.open(str(self.project))
        teams = ProjectTeams(
            lambda folder: TeamFollower(
                ProjectFiles(folder, lambda path: path.open("rb")), now=lambda: self.now
            ),
            offices=offices.current,
            settle=RoleBook(self.board.roles, attachments).settle,
            arrange=lambda _: None,
        )
        teams.interval = offices.interval = look
        sources = replace(
            self.world.sources(),
            offices=offices,
            attachments=attachments,
            teams=teams,
            founder=Founder(lambda folder: ProjectGround(Path(folder))),
            boards=OfficeBoards(Counting(BoardFile(self.own)), lambda: NOON),
            board=self.board,
        )
        with running(Building(sources, lambda: NOON)) as (client, _, _):
            self.office = Office(client, FakeMailboxes())
            yield

    def says(self, path: str = "", **body: object) -> tuple[int, Any]:
        return self.office.says(f"bueros/{self.id}/rollen{path}", **body)

    def refused(self, path: str = "", **body: object) -> tuple[int, str]:
        status, answer = self.says(path, **body)
        return status, answer["detail"]

    @property
    def shown(self) -> dict[str, Any]:
        [office] = self.office.client.get("/api/stand").json()["bueros"]
        return office

    def names(self) -> tuple[list[str], list[str]]:
        office = self.shown
        lists = office["rollen"], office["rollen_ausgeblendet"]
        return tuple([each["name"] for each in rows] for rows in lists)  # pyright: ignore[reportReturnType]

    def until(self, names: list[str], hidden: list[str] | None = None) -> None:
        end = time.monotonic() + 30
        while self.names() != (names, hidden or []):
            assert time.monotonic() < end, self.names()
            time.sleep(0.005)

    def saved(self) -> dict[str, Any]:
        raw = json.loads((self.own / "einstellungen.json").read_text(encoding="utf-8"))
        return raw["bueros"][0].get("rollen", {})


@pytest.fixture
def site(tmp_path: Path) -> Site:
    return Site(tmp_path)


def test_a_role_joins_a_running_team_and_its_file_stays_as_it_is(site: Site) -> None:
    file = site.with_team()
    with site.open():
        assert site.says(name="Ton", aufgabe="macht Klänge") == (200, {"rolle": "Ton"})
        site.until(["Leitung", "Spiel", "Ton"])
        [_, _, ton] = site.shown["rollen"]
        assert ton == {
            "name": "Ton",
            "aufgabe": "macht Klänge",
            "tisch": None,
            "ausstattung": "ton",
            "prueft_mit": "ja",
            "zuletzt": None,
            "ausgeblendet": False,
        }
        assert not (site.project / "docs" / "ton").exists()  # Sie übergibt am Board.
        assert site.refused(name="ton", aufgabe="x") == (
            409,
            "Die Rolle „Ton“ gibt es hier schon.",
        )
        assert site.says(
            "/aendern", rolle="Spiel", name="Bau", aufgabe="baut den Kran"
        ) == (204, None)  # fmt: skip
        assert site.says(name="Licht", aufgabe="leuchtet") == (200, {"rolle": "Licht"})
        site.until(["Leitung", "Bau", "Ton", "Licht"])
        assert site.shown["rollen"][1]["aufgabe"] == "baut den Kran"
        table = site.shown["team"]["rollentabelle"]
        assert table == {
            "uebernommen_am": NOON.astimezone().isoformat(timespec="seconds"),
            "rollen": ["Leitung", "Spiel"],
            "ausgelassen": [],
            "anders": [],
            "alte_uebergaben": False,
        }
    assert file.read_text(encoding="utf-8") == PROCEDURE
    with site.open():  # Auch nach einem Neustart zählt die Tabelle nicht mehr.
        assert site.names() == (["Leitung", "Bau", "Ton", "Licht"], [])


def test_another_table_is_taken_over_when_he_says_so(site: Site) -> None:
    file = site.with_team()
    with site.open():
        assert site.names() == (["Leitung", "Spiel"], [])
    rows = "| Spiel | baut Kräne | |\n| Ton | macht Klänge | |\n"
    file.write_text(PROCEDURE.replace("| Spiel | baut | docs/spiel/ |\n", rows), encoding="utf-8")
    with site.open():
        assert site.names() == (["Leitung", "Spiel"], [])
        assert site.shown["team"]["rollentabelle"]["anders"] == [
            {"name": "Spiel", "aufgabe": "baut Kräne"},
            {"name": "Ton", "aufgabe": "macht Klänge"},
        ]
        assert site.says("/uebernehmen") == (204, None)
        site.until(["Leitung", "Spiel", "Ton"])
        assert site.shown["rollen"][1]["aufgabe"] == "baut Kräne"


def test_right_after_the_first_look_the_table_does_not_count_any_more(site: Site) -> None:
    file = site.with_team()
    other = PROCEDURE.replace("| Spiel | baut |", "| Ton | singt |")
    with site.open(look=0.02):
        # In einem Zug: Sonst liest das Büro sie vielleicht, während sie noch leer ist.
        fresh = file.with_name("ABLAUF.neu")
        fresh.write_text(other, encoding="utf-8")
        fresh.replace(file)
        site.now += SELDOM
        end = time.monotonic() + 5
        while not site.shown["team"]["rollentabelle"]["anders"]:
            assert time.monotonic() < end
            time.sleep(0.005)
        site.until(["Leitung", "Spiel"])


def test_without_team_files_there_is_no_table_to_take_over(site: Site) -> None:
    with site.open():
        status, why = site.refused("/uebernehmen")
        assert (status, "gleich noch einmal" in why) == (409, True)


def test_a_new_role_brings_its_model_and_its_desk_in_one_step(site: Site) -> None:
    site.with_team()
    sonnet = {"modell": "sonnet", "aufwand": "medium"}
    with site.open():
        # Was nicht geht, lässt auch keine halbe Rolle zurück.
        nothing = {"modell": "nichts", "aufwand": "low"}
        assert site.says(name="Licht", aufgabe="leuchtet", mit=nothing)[0] == 422
        assert site.says(name="Licht", aufgabe="leuchtet", ausstattung="Klavier")[0] == 422
        body: dict[str, Any] = {"aufgabe": "leuchtet", "mit": sonnet, "ausstattung": "texte"}
        assert site.says(name="  Licht  am Kai ", **body) == (200, {"rolle": "Licht am Kai"})
        # Wer bringt, was das Büro kennt, sucht sich keinen Tisch aus.
        assert site.says(name="ton", **body) == (200, {"rolle": "Ton"})
        site.until(["Leitung", "Spiel", "Licht am Kai", "Ton"])
        shown = site.shown
        assert [each["ausstattung"] for each in shown["rollen"]][2:] == ["texte", "ton"]
        assert shown["modelle"]["rollen"] == [
            {"rolle": "Licht am Kai", **sonnet},
            {"rolle": "Ton", **sonnet},
        ]
    [office] = json.loads((site.own / "einstellungen.json").read_text(encoding="utf-8"))["bueros"]
    assert office["ausstattung"] == {"Licht am Kai": "texte"}


def test_a_hidden_role_stays_away_after_a_restart_although_the_file_names_it(site: Site) -> None:
    file = site.with_team()
    with site.open():
        site.world.people.answer = (person(office=site.id, role="Spiel"),)
        end = time.monotonic() + 5
        while not site.shown["personen"]:
            assert time.monotonic() < end
            time.sleep(0.005)
        assert site.refused("/ausblenden", rolle="Spiel") == (
            409,
            "„Spiel“ hat gerade jemand. Ausblenden geht, sobald die Rolle frei ist.",
        )
        gone = person(office=site.id, role="Spiel", condition=Condition.AWAY)
        site.world.people.answer = (gone,)
        while site.shown["personen"][0]["zustand"] != "weg":
            assert time.monotonic() < end
            time.sleep(0.005)
        assert site.says("/ausblenden", rolle="Spiel") == (204, None)
        assert site.says("/ausblenden", rolle="Spiel") == (204, None)
        site.until(["Leitung"], ["Spiel"])
    with site.open():
        assert site.names() == (["Leitung"], ["Spiel"])
        # Kommt doch jemand mit ihr, ist sie so lange zu sehen.
        site.world.people.answer = (person(office=site.id, role="Spiel"),)
        site.until(["Leitung", "Spiel"])
        assert site.shown["rollen"][1]["ausgeblendet"] is True
        site.world.people.answer = ()
        site.until(["Leitung"], ["Spiel"])
        assert site.says("/zurueckholen", rolle="Spiel") == (204, None)
        site.until(["Leitung", "Spiel"])
        assert "ausgeblendet" not in site.saved()
    assert file.read_text(encoding="utf-8") == PROCEDURE


def test_a_project_without_team_files_has_its_own_roles_and_no_new_files(site: Site) -> None:
    card = site.board.create(
        site.id, Draft(Texts("Kran"), Column.NEXT, meant_for=Meant("Programmierung")), USER
    )
    with site.open():
        assert site.says(name="Rezepte", aufgabe="sammelt Rezepte") == (200, {"rolle": "Rezepte"})
        assert site.says("/ausblenden", rolle="Test") == (204, None)
        assert site.says("/aendern", rolle="Programmierung", name="Backen", aufgabe="backt") == (
            204,
            None,
        )
        roles = ["Leitung", "Backen", "Prüfer", "Rezepte"]
        site.until(roles, ["Test"])
    with site.open():
        assert site.names() == (roles, ["Test"])
    assert list(site.project.iterdir()) == []
    # Was für die Rolle bestimmt war, folgt ihr.
    assert site.board.card(site.id, card).card.meant_for == Meant("Backen")


def test_a_role_somebody_has_belongs_to_the_list_that_becomes_the_own_one(site: Site) -> None:
    """Für eine Website bietet das Büro „Industrie“ nicht an, aber jemand hat sie."""
    (site.project / "index.html").touch()
    site.world.people.answer = (person("p1", site.id, role="Industrie"),)
    website = ["Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer"]
    with site.open():
        site.until([*website, "Industrie"])
        status, why = site.refused("/ausblenden", rolle="Industrie")
        assert (status, "hat gerade jemand" in why) == (409, True)
        assert site.says(name="Regatten", aufgabe="pflegt die Termine")[0] == 200
        site.until([*website, "Industrie", "Regatten"])
    site.world.people.answer = ()
    with site.open():
        assert site.names() == ([*website, "Industrie", "Regatten"], [])


def test_a_board_that_cannot_be_written_stops_the_renaming(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.board.create(site.id, Draft(Texts("Kran"), meant_for=Meant("Spiel")), USER)
    with site.open():
        monkeypatch.setattr("officorama.board.adapters.board_file.sqlite3.connect", _locked)
        status, why = site.refused("/aendern", rolle="Spiel", name="Bau", aufgabe="baut")
        assert (status, why.endswith(".")) == (503, True)
        assert site.saved() == {}


TASKS = {"Leitung": "verteilt", "Spiel": "baut", "Tester": "probiert aus"}


def found(site: Site) -> tuple[int, Any]:
    rows = [{"name": role, "aufgabe": does} for role, does in TASKS.items()]
    return site.office.says(f"bueros/{site.id}/team", rollen=rows, regeln=[])


def test_after_founding_the_chosen_roles_count_and_nothing_from_before(site: Site) -> None:
    with site.open():
        assert site.says("/ausblenden", rolle="Test") == (204, None)
        assert site.shown["team"] is None  # Etwas auszublenden macht noch kein Team.
        assert found(site) == (204, None)
        site.until(list(TASKS))
        rows = site.shown["rollen"]
        assert {each["name"]: each["aufgabe"] for each in rows} == TASKS
        assert not any(each["ausgeblendet"] for each in rows)
        assert [each["rolle"] for each in site.saved()["eigene"]] == list(TASKS)
    with site.open():
        assert site.names() == (list(TASKS), [])


def test_who_has_an_own_list_has_a_team_and_founding_leaves_it(site: Site) -> None:
    with site.open():
        assert site.says(name="Rezepte", aufgabe="sammelt Rezepte") == (200, {"rolle": "Rezepte"})
        before = site.saved()
        site.until(["Leitung", "Programmierung", "Test", "Prüfer", "Rezepte"])
        assert site.shown["team"]
        assert found(site)[0] == 409
        assert (site.saved(), list(site.project.iterdir())) == (before, [])


def test_settings_that_cannot_be_read_or_written_are_said(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = site.own / "einstellungen.json"
    with site.open():
        good = file.read_bytes()
        file.write_bytes(b"{")
        assert found(site)[0] == 503
        assert list(site.project.iterdir()) == []

        file.write_bytes(good)
        with monkeypatch.context() as patch:
            patch.setattr(Settings, "change_offices", _full)
            assert found(site) == (503, {"detail": "Das ließ sich gerade nicht speichern."})
        assert list(site.project.iterdir()) == []

        with monkeypatch.context() as patch:
            patch.setattr("officorama.buero.adapters.own_files._write", _full)
            assert found(site) == (204, None)
        assert "eigene" not in site.saved()
    # In der Datenbank stehen sie, und der nächste Blick holt sie zurück.
    with site.open(look=0.05):
        site.until(list(TASKS))
        assert [each["rolle"] for each in site.saved()["eigene"]] == list(TASKS)


def _full(*_: object) -> None:
    raise OSError("Die Platte ist voll.")


def _opened(*_: object) -> str:
    return ""  # Es ist schon angehängt.


def _locked(*_: object, **__: object) -> None:
    raise sqlite3.OperationalError("database is locked")


def test_every_refusal_is_a_whole_sentence(site: Site) -> None:
    site.with_team()
    with site.open():
        assert site.refused(name="Ton | Bild", aufgabe="x")[0] == 422
        assert site.refused(name="Ton", aufgabe=" ") == (
            422,
            "Schreib dazu, was die Rolle „Ton“ macht.",
        )
        for path in ("/ausblenden", "/zurueckholen"):
            assert site.refused(path, rolle="Licht") == (
                409,
                "Die Rolle „Licht“ gibt es hier nicht mehr.",
            )
        for path, body in (
            ("", {"name": "Ton"}),
            ("/aendern", {"rolle": "Spiel"}),
            ("/ausblenden", {}),
        ):
            assert site.says(path, **body)[0] == 422
        gone = site.office.says("bueros/nirgends/rollen", name="Ton", aufgabe="x")
        assert gone == (404, {"detail": "Dieses Büro gibt es nicht."})
        stranger = site.office.client.post(
            f"/api/bueros/{site.id}/rollen/ausblenden", json={"rolle": "Spiel"}, headers=HEADERS
        )
        assert stranger.status_code == 403
        assert site.office.says("sprache", sprache="en")[0] == 200
        assert site.refused(name="Spiel", aufgabe="x")[1] == "There is already a role “Spiel” here."


def test_a_team_whose_table_cannot_be_read_is_not_changed(site: Site) -> None:
    site.with_team().write_bytes(b"\xff\xfe\xff")
    with site.open():
        assert found(site)[0] == 409
        status, why = site.refused(name="Ton", aufgabe="macht Klänge")
        assert (status, "gleich noch einmal" in why, site.saved()) == (409, True, {})


def test_a_folder_that_is_gone_gets_no_role(site: Site) -> None:
    with site.open():
        pass
    site.project.rmdir()
    settings = Settings(site.own)
    [office] = settings.offices()
    assert office.folder == str(site.project)
    site.project.parent.rmdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(OfficeFolders, "open", _opened)
        with site.open():
            assert site.refused(name="Ton", aufgabe="macht Klänge") == (
                409,
                "Der Ordner dieses Büros ist gerade nicht da.",
            )


def test_the_demo_does_all_of_it_in_memory() -> None:
    sources, now = demo(standing_at=62)
    with running(Building(sources, now)) as (client, _, _):
        office = Office(client, FakeMailboxes())

        def club() -> dict[str, Any]:
            offices = client.get("/api/stand").json()["bueros"]
            return next(each for each in offices if each["id"] == "vereinsseite")

        def names() -> list[str]:
            return [each["name"] for each in club()["rollen"]]

        path = "bueros/vereinsseite"
        [first, *_] = club()["personen"]
        assert office.says(f"personen/{first['id']}/rolle", rolle="Programmierung")[0] == 204
        renamed = {"rolle": "Programmierung", "name": "Seiten", "aufgabe": "baut Seiten"}
        assert office.says(f"{path}/rollen/aendern", **renamed)[0] == 204
        end = time.monotonic() + 5
        while club()["personen"][0]["rolle"] != "Seiten":
            assert time.monotonic() < end
            time.sleep(0.005)
        assert office.says(f"{path}/rollen/ausblenden", rolle="Seiten")[0] == 409
        assert office.says(f"{path}/rollen/ausblenden", rolle="Gestaltung")[0] == 204
        while "Gestaltung" in names():
            assert time.monotonic() < end
            time.sleep(0.005)
        assert "Seiten" in names()


def test_in_the_demo_a_role_hidden_before_can_be_started_after_founding() -> None:
    sources, now = demo(standing_at=62)
    with running(Building(sources, now)) as (client, _, _):
        office, path = Office(client, FakeMailboxes()), "bueros/vereinsseite"
        chosen = ["Leitung", "Programmierung", "Test"]  # „Test“ ist dort ausgeblendet.
        rows = [{"name": role, "aufgabe": "macht das"} for role in chosen]
        assert office.says(f"{path}/team", rollen=rows, regeln=[])[0] == 204

        def club() -> dict[str, Any]:
            offices = client.get("/api/stand").json()["bueros"]
            return next(each for each in offices if each["id"] == "vereinsseite")

        end = time.monotonic() + 5
        while [each["name"] for each in club()["rollen"]] != chosen:
            assert time.monotonic() < end
            time.sleep(0.005)
        for role in chosen:
            assert office.says(f"{path}/sitzungen", rolle=role) == (204, None)
