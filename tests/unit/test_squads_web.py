"""Feste Teams über echtes HTTP: speichern, kopieren, vorher nachsehen, starten; mit der echten
Einstellungsdatei und mit der Vorführung."""

import json
import os
import time
from collections.abc import Callable, Collection, Generator, Iterable
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.application.board import Board
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.needs import Needs
from officorama.buero.domain.readings import Office as Place
from officorama.buero.domain.starting import Earlier, first_task
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import sentence
from officorama.shared.office import office_id
from tests.unit.boards import GAME as GAMER
from tests.unit.boards import Desk
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeMailboxes
from tests.unit.proposing import proposing
from tests.unit.test_app import Office, running
from tests.unit.test_starting import FakeStarts, talk

QUICK = Pace(publish=0.01, muster=0.01)
GAME = {"rolle": "Spiel"}
WHOLE_GAME = {"rolle": "Spiel", "mit": None, "fortsetzen": False, "auftrag": ""}
ART = {
    "rolle": "Grafik",
    "mit": {"modell": "sonnet", "aufwand": "medium"},
    "fortsetzen": True,
    "auftrag": "Mal den Kran\nin Rot",
}


class Starts(FakeStarts):
    """Wie `FakeStarts`, in jedem Ordner."""

    def earlier(self, folder: str, team: Collection[str] = ()) -> Iterable[Earlier]:
        return iter(self.talks)


class Measured:
    """Der Verlauf, so weit ihn ein Team braucht."""

    def __init__(self) -> None:
        self.failure: Exception | None = None
        self.since: datetime | None = None

    def needs(self, office: Place, since: datetime) -> Needs:
        self.since = since
        if self.failure:
            raise self.failure
        return Needs({"Spiel": 512.4}, 700.6)


class Street:
    """Zwei Büros mit echten Ordnern und echter Einstellungsdatei."""

    def __init__(self, folder: Path) -> None:
        self.own = folder / "eigenes"
        self.projects = [folder / "Hafen", folder / "Turm"]
        for project in self.projects:
            project.mkdir()
            (project / "project.godot").touch()  # Also gibt es hier „Spiel“ und „Grafik“.
        self.harbour, self.tower = (office_id(str(project)) for project in self.projects)
        self.world = FakeWorld()
        self.world.people.answer = ()
        self.starts = Starts()
        self.measured: Measured | None = Measured()
        self.board: Board | None = None
        self.office: Office

    @contextmanager
    def open(self) -> Generator[None]:
        settings, folders = Settings(self.own), Folders()
        proposed = proposing()
        attachments = OfficeFolders(settings, folders, proposed, lambda: (), None)
        for project in self.projects:
            attachments.open(str(project))
        offices = AttachedOffices(settings, folders, proposed)
        offices.interval = 60  # Von selbst sieht hier niemand nach.
        sources = replace(
            self.world.sources(),
            offices=offices,
            attachments=attachments,
            starts=self.starts,
            daybook=self.measured,  # pyright: ignore[reportArgumentType]
            board=self.board,
        )
        with running(Building(sources, lambda: NOON, QUICK)) as (client, _, _):
            self.office = Office(client, FakeMailboxes())
            yield

    def says(self, path: str = "", office: str | None = None, **body: object) -> tuple[int, Any]:
        return self.office.says(f"bueros/{office or self.harbour}/teams{path}", **body)

    def refused(self, path: str = "", office: str | None = None, **body: object) -> tuple[int, str]:
        status, answer = self.says(path, office, **body)
        return status, answer["detail"]

    def look(self, office: str | None = None) -> tuple[int, Any]:
        path = f"/api/bueros/{office or self.harbour}/teams/bedarf"
        answer = self.office.client.get(path)
        return answer.status_code, answer.json()

    def shown(self, office: str | None = None) -> dict[str, Any]:
        offices = self.office.client.get("/api/stand").json()["bueros"]
        return next(each for each in offices if each["id"] == (office or self.harbour))

    def until(
        self, there: Callable[[dict[str, Any]], bool], office: str | None = None
    ) -> dict[str, Any]:
        return until(lambda: self.shown(office), there)

    def names(self, *names: str) -> None:
        self.until(lambda office: [each["name"] for each in office["teams"]] == list(names))


@pytest.fixture
def street(tmp_path: Path) -> Street:
    return Street(tmp_path)


def until(
    look: Callable[[], dict[str, Any]], there: Callable[[dict[str, Any]], bool]
) -> dict[str, Any]:
    end = time.monotonic() + 8
    while not there(shown := look()):
        assert time.monotonic() < end, (shown["teams"], shown["teamstart"])
        time.sleep(0.01)
    return shown


def stands(office: dict[str, Any]) -> dict[str, str]:
    start = office["teamstart"]
    return {each["rolle"]: each["stand"] for each in start["mitglieder"]} if start else {}


def test_squads_are_saved_changed_and_survive_a_restart(street: Street) -> None:
    with street.open():
        assert street.shown()["teams"] == []
        assert street.says(name=" Alle ", mitglieder=[GAME, ART]) == (204, None)
        assert street.says(name="Nur Spiel", mitglieder=[GAME]) == (204, None)
        street.names("Alle", "Nur Spiel")
        assert street.says("/standard", name="Nur Spiel") == (204, None)
        street.names("Nur Spiel", "Alle")
        assert street.says(name="Bau", mitglieder=[GAME], bisher="Nur Spiel") == (204, None)
        street.names("Bau", "Alle")
    with street.open():
        assert street.shown()["teams"] == [
            {"name": "Bau", "mitglieder": [WHOLE_GAME]},
            {"name": "Alle", "mitglieder": [WHOLE_GAME, ART]},
        ]
        for name in ("Bau", "Alle", "Alle"):
            assert street.says("/loeschen", name=name) == (204, None)
        street.names()
    assert "teams" not in (street.own / "einstellungen.json").read_text(encoding="utf-8")


def test_what_cannot_be_saved_says_why(street: Street, monkeypatch: pytest.MonkeyPatch) -> None:
    with street.open():
        assert street.refused(name="", mitglieder=[GAME]) == (409, "Gib dem Team einen Namen.")
        half = "\ud83d"  # Ein halbes Emoji, wie es ein Browser schicken kann.
        assert street.says(name=f"Hafen{half}", mitglieder=[GAME])[0] == 204
        street.until(lambda office: len(office["teams"]) == 1)
        for model, why in (
            ({"modell": "fremd", "aufwand": "high"}, "Modell"),
            ({"modell": "sonnet", "aufwand": "fremd"}, "Aufwand"),
        ):
            status, said = street.refused(name="Alle", mitglieder=[GAME | {"mit": model}])
            assert status == 422
            assert why in said or "Stufe" in said
        assert street.refused(office="fremd", name="Alle", mitglieder=[GAME])[0] == 404

        def full(*_: object) -> None:
            raise OSError("voll")

        monkeypatch.setattr(os, "replace", full)
        assert street.refused(name="Alle", mitglieder=[GAME]) == (
            503,
            "Das ließ sich gerade nicht speichern. Es bleibt, wie es war.",
        )


def test_a_squad_is_a_template_for_another_project(street: Street) -> None:
    with street.open():
        ton = {"rolle": "Ton und Musik"}
        street.says(name="Alle", mitglieder=[GAME, ton])
        street.names("Alle")
        assert street.says("/kopieren", name="Alle", nach=street.tower) == (204, None)
        copied = street.until(lambda office: office["teams"], street.tower)["teams"]
        # Auch die Rolle, die es dort nicht gibt. Die Seite bietet sie an.
        assert copied == street.shown()["teams"]
        assert street.refused("/kopieren", name="Alle", nach=street.tower) == (
            409,
            "Ein Team „Alle“ gibt es dort schon.",
        )
        assert street.refused("/kopieren", name="Fremd", nach=street.tower)[0] == 409
        assert street.refused("/kopieren", "fremd", name="Alle", nach=street.tower)[0] == 404
        assert street.refused("/kopieren", name="Alle", nach="fremd")[0] == 404


def test_before_the_start_it_says_what_the_squad_needs(street: Street) -> None:
    street.starts.talks = (talk("g-1", "Grafik"), talk("t-1", "Regatten"))
    with street.open():
        street.says(name="Alle", mitglieder=[GAME, ART, {"rolle": "Regatten"}])
        street.names("Alle")
        zeit = NOON.isoformat(timespec="seconds")
        expected: dict[str, object] = {
            "ram_mb": {"Spiel": 512},
            "ram_mb_sonst": 701,
            # „Regatten“ gibt es hier nicht als Rolle, also auch kein Gespräch zum Fortsetzen.
            "gespraeche": {"Grafik": {"titel": "Gespräch g-1", "zeit": zeit}},
            "macht_weiter": {},
            "karten": {},
        }
        assert street.look() == (200, expected)
        assert street.measured
        assert street.measured.since == NOON - timedelta(days=7)
        # Weiß es etwas nicht, lässt sich trotzdem starten.
        street.measured.failure = SourceError("kaputt")
        street.starts.unclear = True
        nothing: dict[str, object] = {"ram_mb": {}, "ram_mb_sonst": None, "gespraeche": None}
        nothing["macht_weiter"] = {}
        nothing["karten"] = {}
        assert street.look() == (200, nothing)
        assert street.look("fremd")[0] == 404


def test_it_says_who_goes_on_by_themselves_and_one_click_makes_them(street: Street) -> None:
    desk = Desk(street.own, street.harbour)
    desk.add()
    desk.board.hand_over(street.harbour, None, "Der Kran hält.", GAMER)
    street.board = desk.board
    with street.open():
        street.says(name="Alle", mitglieder=[GAME, {"rolle": "Leitung"}])
        street.names("Alle")
        [(role, at)] = street.look()[1]["macht_weiter"].items()
        assert (role, datetime.fromisoformat(at)) == ("Spiel", desk.clock.now)
        assert street.says("/starten", name="Alle", rollen=["Spiel"]) == (204, None)
        # Der Stand sagt schon „startet“, kurz bevor der Auftrag hinausgeht.
        street.until(lambda _: bool(street.starts.tasks))
        assert street.starts.tasks == [first_task("Spiel")]


def test_a_conversation_without_a_title_says_so(street: Street) -> None:
    untitled = replace(talk("g-1", "Grafik"), title=sentence("starting.untitled"))
    street.starts.talks = (untitled,)
    with street.open():
        status, needs = street.look()
    assert (status, needs["gespraeche"]["Grafik"]["titel"]) == (200, "Ohne Titel")


def test_without_a_history_the_need_is_unknown(street: Street) -> None:
    street.measured = None
    with street.open():
        _, needs = street.look()
    assert (needs["ram_mb"], needs["ram_mb_sonst"]) == ({}, None)


def test_one_click_brings_the_whole_squad(street: Street) -> None:
    with street.open():
        street.says(name="Alle", mitglieder=[GAME, {"rolle": "Leitung"}, ART])
        street.names("Alle")
        assert street.says("/starten", name="Alle", rollen=["Leitung", "Spiel"]) == (204, None)
        assert street.refused("/starten", name="Alle", rollen=["Spiel"]) == (
            409,
            "Hier startet gerade schon ein Team. Warte, bis alle da sind, oder brich es ab.",
        )
        assert street.refused("/gesehen")[0] == 409
        street.until(lambda office: stands(office) == {"Leitung": "startet", "Spiel": "wartet"})
        street.starts.fails = OSError("voll")
        street.world.people.answer = (person("p1", street.harbour, role="Leitung"),)
        office = street.until(lambda office: stands(office).get("Spiel") == "gescheitert")
        assert office["teamstart"] == {
            "name": "Alle",
            "laeuft": False,
            "mitglieder": [
                {"rolle": "Leitung", "stand": "da", "grund": None, "neu_begonnen": False},
                {
                    "rolle": "Spiel",
                    "stand": "gescheitert",
                    "grund": "Die Sitzung ließ sich nicht starten.",
                    "neu_begonnen": False,
                },
            ],
        }
        street.starts.fails = None
        assert street.says("/nochmal", rolle="Spiel") == (204, None)
        street.until(lambda office: stands(office)["Spiel"] == "startet")
        assert street.says("/abbrechen") == (204, None)
        assert [role for _, role in street.starts.places] == ["Leitung", "Spiel"]
        # Abgewählt war nur für heute.
        assert len(street.shown()["teams"][0]["mitglieder"]) == 3
        people = [
            person(f"p{n}", street.harbour, role=r) for n, r in enumerate(("Leitung", "Spiel"))
        ]
        street.world.people.answer = tuple(people)
        street.until(lambda office: stands(office)["Spiel"] == "da")
        assert street.says("/gesehen") == (204, None)
        street.until(lambda office: office["teamstart"] is None)


def test_an_office_that_is_gone_has_no_start(street: Street) -> None:
    with street.open():
        for path, body in (("/abbrechen", {}), ("/nochmal", GAME), ("/gesehen", {})):
            assert street.says(path, office="weg", **body)[0] == 404


def test_nobody_comes_when_the_office_opens(street: Street) -> None:
    """Auch nicht, wenn es mitten im Start geschlossen wurde: Das macht nur ein Klick."""
    with street.open():
        street.says(name="Alle", mitglieder=[GAME, {"rolle": "Leitung"}])
        street.names("Alle")
        street.says("/starten", name="Alle", rollen=["Leitung", "Spiel"])
        street.until(lambda office: stands(office).get("Leitung") == "startet")
    street.world.people.answer = (person("p1", street.harbour, role="Leitung"),)
    with street.open():
        time.sleep(0.1)
        assert street.shown()["teamstart"] is None
    assert [role for _, role in street.starts.places] == ["Leitung"]


def test_only_where_sessions_can_start() -> None:
    world = FakeWorld()
    building = Building(world.sources(), lambda: NOON)
    assert building.squadding is None
    assert Building(not_connected(), lambda: NOON).squadding is None


def test_a_file_written_by_hand_costs_only_what_is_wrong(street: Street) -> None:
    with street.open():
        street.says(name="Alle", mitglieder=[GAME])
        street.names("Alle")
    file = street.own / "einstellungen.json"
    settings = json.loads(file.read_text(encoding="utf-8"))
    odd = {"name": "Seltsam", "mitglieder": [{"rolle": "Spiel", "mit": "x", "fortsetzen": "ja"}]}
    [entry] = [each for each in settings["bueros"] if each.get("teams")]
    entry["teams"] = [*entry["teams"], {"name": 7}, "Alle", odd]
    file.write_text(json.dumps(settings), encoding="utf-8")
    with street.open():
        assert street.shown()["teams"] == [
            {"name": "Alle", "mitglieder": [WHOLE_GAME]},
            {"name": "Seltsam", "mitglieder": [WHOLE_GAME]},
        ]


def test_the_demo_shows_a_squad_and_what_it_needs() -> None:
    sources, clock = demo(standing_at=82)
    with running(Building(sources, clock, QUICK)) as (client, _, _):
        office = Office(client, FakeMailboxes())
        squad = client.get("/api/stand").json()["bueros"][0]["teams"][0]
        assert (squad["name"], len(squad["mitglieder"])) == ("Alle", 7)
        needs = client.get("/api/bueros/mondhafen/teams/bedarf").json()
        # Die Grafik rendert in Blender und braucht darum mehr als alle anderen.
        assert max(needs["ram_mb"], key=needs["ram_mb"].get) == "Grafik"
        assert needs["gespraeche"]["Tester"]["titel"]
        path = "bueros/mondhafen/teams/starten"
        assert office.says(path, name="Alle", rollen=["Tester", "Prüfer"])[0] == 204
        here = until(
            lambda: client.get("/api/stand").json()["bueros"][0],
            lambda office: set(stands(office).values()) == {"da"},
        )
        assert set(stands(here)) == {"Tester", "Prüfer"}
