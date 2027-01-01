"""„Team einrichten“ im laufenden Büro, über echtes HTTP: Vorschau, anlegen, Absagen."""

import asyncio
import time
from collections.abc import Callable, Generator
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.roles import RoleList
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_board import DemoBoard
from officorama.buero.adapters.demo_offices import DemoOffices
from officorama.buero.adapters.own_files import PeopleFile, PlacesFile
from officorama.buero.adapters.project_teams import ProjectTeams
from officorama.buero.application.building import Building
from officorama.buero.application.founding import Founding
from officorama.buero.application.rolebook import AlreadyFoundedError, RoleBook
from officorama.buero.application.staff import Staff
from officorama.buero.domain.offices import changed
from officorama.buero.domain.readings import Office as Row
from officorama.buero.domain.recasting import CrewRefusedError
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.adapters.project_ground import ProjectGround
from officorama.team.application.following import TeamFollower
from officorama.team.application.founding import Founder
from officorama.team.domain.team import Job, Team
from tests.unit.offices import NOON, FakeWorld
from tests.unit.post import FakeMailboxes
from tests.unit.test_app import HEADERS, Office, running

ROLES = ["Leitung", "Ton"]


class Kept(DemoOffices):
    """Die Büros von `world`, nur im Speicher."""

    def __init__(self, world: FakeWorld) -> None:
        self.world = world

    def change(self, office: str, change: Callable[[Row], Row]) -> None:
        offices = self.world.offices
        assert not isinstance(offices.answer, Exception)
        offices.answer = changed(offices.answer, office, change)


TASKS = {"Leitung": "verteilt | sammelt", "Ton": "macht Klänge"}


class Site:
    """Ein Büro mit echtem Ordner und eines, dessen Laufwerk fehlt."""

    def __init__(self, office: Office, project: Path) -> None:
        self.office = office
        self.project = project

    def says(
        self, path: str, roles: list[str], rules: list[dict[str, Any]] | None = None
    ) -> tuple[int, Any]:
        rows = [{"name": role, "aufgabe": TASKS.get(role, "baut")} for role in roles]
        more: dict[str, Any] = {} if path.endswith("vorschau") else {"regeln": rules or []}
        return self.office.says(f"bueros/{path}", rollen=rows, **more)

    def untouched(self) -> bool:
        """Im Projekt ist nichts entstanden."""
        return list(self.project.iterdir()) == []

    def rules(self, office: str = "hafen") -> list[tuple[str, list[str]]]:
        """Was am Board als Arbeitsregel steht."""
        answer = self.office.client.get(f"/api/bueros/{office}/regeln").json()
        return [(each["text"], each["fuer"]) for each in answer["regeln"]]

    def until_team(self, office: str = "hafen") -> dict[str, Any]:
        end = time.monotonic() + 5
        while not (team := self.team(office)):
            assert time.monotonic() < end
            time.sleep(0.005)
        return team

    def proposed(self, office: str = "hafen") -> tuple[int, Any]:
        answer = self.office.client.get(f"/api/bueros/{office}/team/vorschlag")
        return answer.status_code, answer.json()

    def team(self, office: str = "hafen") -> dict[str, Any] | None:
        state = self.office.client.get("/api/stand").json()
        [found] = [each["team"] for each in state["bueros"] if each["id"] == office]
        return cast("dict[str, Any] | None", found)


@pytest.fixture
def site(tmp_path: Path) -> Generator[Site]:
    project = tmp_path / "Häfen" / "Mein Hafen"
    project.mkdir(parents=True)
    world = FakeWorld()
    world.offices.answer = (
        Row("hafen", "Hafen", str(project)),
        Row("weg", "Weg", str(tmp_path / "Weg"), found=False),
    )
    teams = ProjectTeams(
        lambda folder: TeamFollower(
            ProjectFiles(folder, lambda path: path.open("rb")), now=lambda: NOON
        ),
        offices=lambda: world.offices.answer,  # pyright: ignore[reportArgumentType]
        settle=lambda _, teams: teams,
        arrange=lambda _: None,
    )
    teams.interval = 60  # Von selbst sieht hier niemand nach.
    staff = Staff(PeopleFile(tmp_path), PlacesFile(tmp_path), lambda: NOON, lambda: "p-1")
    founder = Founder(lambda folder: ProjectGround(Path(folder)))
    sources = replace(
        world.sources(),
        teams=teams,
        founder=founder,
        floor=staff,
        attachments=Kept(world),
        board=Board(BoardFile(tmp_path), lambda: NOON),
    )
    with running(Building(sources, lambda: NOON)) as (client, _, _):
        yield Site(Office(client, FakeMailboxes()), project)


def test_a_team_is_shown_first_and_then_stands_at_the_board(site: Site) -> None:
    assert site.team() is None
    status, preview = site.says("hafen/team/vorschau", ROLES)
    assert status == 200
    assert preview["plaetze"] == ["leitung", "spiel"]
    assert preview["regeln"][-1]["fuer"] == ["Leitung"]
    assert (site.team(), site.rules(), site.untouched()) == (None, [], True)

    # Er ändert eine und lässt eine weg; ans Board kommt genau, was er stehen ließ.
    first, _, *others = preview["regeln"]
    wanted = [{**first, "text": "Erst testen, dann melden."}, *others]
    assert site.says("hafen/team", ROLES, wanted) == (204, None)
    assert site.until_team()["rueckblick_ab"] == 5
    assert site.rules() == [(each["text"], each["fuer"]) for each in wanted]
    [hafen, _] = site.office.client.get("/api/stand").json()["bueros"]
    assert {each["name"]: each["aufgabe"] for each in hafen["rollen"]} == TASKS

    # Wer noch einmal drückt, ändert nichts.
    status, refused = site.says("hafen/team", ["Spiel"], [{"text": "Anders.", "fuer": []}])
    assert (status, "gibt es schon ein Team" in refused["detail"]) == (409, True)
    assert len(site.rules()) == len(wanted)
    assert site.untouched()


def test_a_team_may_begin_without_any_rule(site: Site) -> None:
    assert site.says("hafen/team", ROLES) == (204, None)
    assert site.until_team()
    assert site.rules() == []


def test_without_people_nobody_knows_where_a_role_would_sit() -> None:
    founder = Founder(lambda _: ProjectGround(Path()))
    book = RoleBook(RoleList(DemoBoard(), lambda: NOON), Kept(FakeWorld()))
    founding = Founding(founder, book, offices=lambda: (), teams=dict, changed=lambda: None)
    assert asyncio.run(founding.places("hafen", [Job("Ton", "macht Klänge")])) == (None,)


@pytest.mark.parametrize(
    ("teams", "refusal"),
    [
        ({"hafen": Team(jobs=(Job("Kran", "hebt"),))}, AlreadyFoundedError),
        ({"hafen": Team(unclear=True)}, CrewRefusedError),
        ({}, CrewRefusedError),
    ],
)
def test_a_table_from_before_comes_first(teams: dict[str, Team], refusal: type[Exception]) -> None:
    """Gleich übernimmt das Büro sie, und dann gälten zwei. Weiß es nicht, was in der Datei steht,
    gründet es auch keines."""
    kept, board = Kept(FakeWorld()), DemoBoard()
    offices = (Row("hafen", "Hafen", "D:\\Hafen"),)
    kept.world.offices.answer = offices
    founding = Founding(
        Founder(lambda _: ProjectGround(Path())),
        RoleBook(RoleList(board, lambda: NOON), kept),
        offices=lambda: offices,
        teams=lambda: teams,
        changed=lambda: None,
    )
    with pytest.raises(refusal):
        asyncio.run(founding.found("hafen", [Job("Ton", "macht Klänge")], ()))
    assert kept.world.offices.answer == offices
    assert RoleList(board, lambda: NOON).look("hafen").roster == ()


def test_every_refusal_is_a_whole_sentence(site: Site) -> None:
    def refused(path: str, roles: list[str] = ROLES) -> tuple[int, str]:
        status, answer = site.says(path, roles)
        return status, answer["detail"]

    for path in ("team", "team/vorschau"):
        assert refused(f"nirgends/{path}") == (404, "Dieses Büro gibt es nicht.")
        gone = (409, "Der Ordner dieses Büros ist gerade nicht da.")
        assert refused(f"weg/{path}") == gone
        assert refused(f"hafen/{path}", ["Ton | Musik"])[0] == 422
        assert refused(f"hafen/{path}", [])[1].endswith(".")
        assert site.says(f"hafen/{path}", ["\ud83d"])[0] == 422
        for wrong in ("Ton", ["Ton"], [{"name": "Ton"}], [{"name": "Ton", "aufgabe": None}]):
            assert site.office.says(f"bueros/hafen/{path}", rollen=wrong)[0] == 422
        silent = site.office.says(f"bueros/hafen/{path}", rollen=[{"name": "Ton", "aufgabe": " "}])
        assert silent == (422, {"detail": "Schreib dazu, was die Rolle „Ton“ macht."})
    nobody: list[str] = []
    unfit = ("Erst testen.", ["Erst testen."], [{"fuer": nobody}])
    for rules in unfit:
        rows = [{"name": "Ton", "aufgabe": "macht Klänge"}]
        assert site.office.says("bueros/hafen/team", rollen=rows, regeln=rules)[0] == 422
    long: list[dict[str, Any]] = [{"text": "x" * 2_000, "fuer": []}]
    status, why = site.says("hafen/team", ROLES, long)
    assert (status, why["detail"].endswith(".")) == (422, True)
    assert (site.team(), site.rules(), site.untouched()) == (None, [], True)


def test_nobody_else_founds_a_team(site: Site) -> None:
    for path in ("team", "team/vorschau"):
        answer = site.office.client.post(
            f"/api/bueros/hafen/{path}", json={"rollen": [], "regeln": []}, headers=HEADERS
        )
        assert answer.status_code == 403
    assert not (site.project / "docs").exists()


def test_the_proposal_fits_what_lies_in_the_folder(site: Site) -> None:
    status, empty = site.proposed()
    assert (status, empty["art"], empty["weil"], empty["leer"]) == (200, "unklar", None, True)
    (site.project / "app").mkdir()
    (site.project / "app" / "package.json").write_bytes(b"")
    _, found = site.proposed()
    assert (found["art"], found["weil"], found["leer"]) == ("programm", "app/package.json", False)
    assert found["arten"] == [
        {
            "art": "spiel",
            "rollen": ["Leitung", "Spiel", "Grafik", "Test", "Prüfer"],
            "zu_zweit": ["Leitung", "Spiel"],
        },
        {
            "art": "programm",
            "rollen": ["Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer"],
            "zu_zweit": ["Leitung", "Programmierung"],
        },
        {
            "art": "texte",
            "rollen": ["Leitung", "Recherche", "Texte", "Prüfer"],
            "zu_zweit": ["Leitung", "Texte"],
        },
        {
            "art": "unklar",
            "rollen": ["Leitung", "Programmierung", "Test", "Prüfer"],
            "zu_zweit": ["Leitung", "Programmierung"],
        },
    ]
    assert not (site.project / "docs").exists()
    assert site.proposed("nirgends") == (404, {"detail": "Dieses Büro gibt es nicht."})
    assert site.proposed("weg")[0] == 409


def test_refusals_follow_the_page_and_the_rules_the_language_of_the_office(site: Site) -> None:
    assert site.office.says("sprache", sprache="en")[0] == 200
    assert site.says("hafen/team", []) == (422, {"detail": "Choose at least one role."})
    # Das Büro schreibt weiter deutsch, auch wenn die Oberfläche Englisch spricht.
    [first, *_] = site.says("hafen/team/vorschau", ROLES)[1]["regeln"]
    assert first["text"].startswith("Eine Karte geht erst zum Prüfen")
    assert site.says("hafen/team", ROLES)[0] == 204
    status, again = site.says("hafen/team", ROLES)
    assert (status, "already has a team" in again["detail"]) == (409, True)


def test_the_demo_founds_a_team_without_touching_the_disk() -> None:
    sources, now = demo(standing_at=62)
    with running(Building(sources, now)) as (client, _, _):
        site = Site(Office(client, FakeMailboxes()), Path())
        assert site.team("vereinsseite") is None
        _, website = site.proposed("vereinsseite")
        assert (website["art"], website["weil"]) == ("programm", "package.json")
        assert site.team("mondhafen")
        assert site.says("mondhafen/team", ROLES)[0] == 409
        rules = site.says("vereinsseite/team/vorschau", ROLES)[1]["regeln"]
        assert site.says("vereinsseite/team", ROLES, rules)[0] == 204
        assert site.until_team("vereinsseite")
        assert [text for text, _ in site.rules("vereinsseite")] == [each["text"] for each in rules]
        assert site.says("vereinsseite/team", ROLES)[0] == 409
