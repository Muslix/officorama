"""Die Arbeitsregeln aus den Dateien über echtes HTTP, so wie die Ansicht sie holt."""

import json
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx2
import pytest

from officorama.board.adapters.board_file import NAME
from officorama.board.application.board import Board
from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from officorama.shared.language import Language
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.application.rule_files import RuleFiles
from tests.unit.boards import Clock
from tests.unit.offices import NOON
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_moving_web import Harbour, until
from tests.unit.test_wire import differences, example

ROUTE = "/api/bueros/<id>/regeldateien"
RULES = """# Ablauf

Diese Datei liest jeder zuerst.

## Arbeiten

- Nie direkt auf main pushen.

### Nur für die Leitung

- Erst fragen.
"""


class Project(Harbour):
    """Mit einer `ABLAUF.md` und einer Schnittstelle dazu."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.rules = self.file.with_name("ABLAUF.md")
        self.rules.write_text(RULES, encoding="utf-8", newline="\n")

    @contextmanager
    def opened(self) -> Generator[Site]:
        self.world.teams.answer = self.teams()
        sources = replace(
            self.world.sources(),
            offices=self.offices,
            boards=self.boards,
            board=Board(self.store, Clock()),
            rule_files=RuleFiles(
                lambda each: ProjectFiles(Path(each), lambda path: path.open("rb"))
            ),
            language=self.language,
        )
        with running(Building(sources, lambda: NOON, Pace(publish=0.01))) as (client, _, _):
            until(Site(client, self.id), lambda _: True)
            yield Site(client, self.id)


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path)


def wanted(preview: Any) -> dict[str, object]:
    """Was die Ansicht ohne einen Klick schickt."""
    rules = [
        {"text": each["text"], "fuer": each["fuer"]}
        for each in preview["absaetze"]
        if each["angehakt"]
    ]
    return {"pruefsumme": preview["pruefsumme"], "regeln": rules}


def told(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["detail"]


def test_from_the_files_to_the_board(project: Project) -> None:
    before = project.files()
    with project.opened() as site:
        found = site.get("regeldateien")
        assert list(differences(example(ROUTE), found)) == []
        assert [(each["text"], each["regelt_buero"]) for each in found["absaetze"][:2]] == [
            ("Diese Datei liest jeder zuerst.", "datei"),
            ("Nie direkt auf main pushen.", None),
        ]
        titles = ["Ablauf", "Arbeiten", "Nur für die Leitung"]
        assert found["absaetze"][2]["stellen"] == [
            {"datei": "docs/team/ABLAUF.md", "ueberschriften": titles}
        ]
        answer = site.post("regeldateien", wanted(found))
        ticked = [each for each in found["absaetze"] if each["angehakt"]]
        assert (answer.status_code, answer.json()) == (200, {"neu": len(ticked)})
        rules = [(each["text"], each["fuer"]) for each in site.get("regeln")["regeln"]]
        assert rules[:2] == [("Nie direkt auf main pushen.", []), ("Erst fragen.", ["Leitung"])]
        assert site.get("regeldateien")["absaetze"][1]["am_board"]
    assert project.files() == before


def test_a_refusal_says_why(project: Project) -> None:
    with project.opened() as site:
        found = site.get("regeldateien")
        empty = {"pruefsumme": found["pruefsumme"], "regeln": [{"text": " "}]}
        assert site.post("regeldateien", empty).status_code == 422
        project.rules.write_text(f"{RULES}\nNeu.\n", encoding="utf-8", newline="\n")
        status, words = told(site.post("regeldateien", wanted(found)))
        assert (status, words.startswith("Die Dateien haben sich geändert")) == (409, True)

        project.rules.write_bytes(b"\xff\xfe\xff")
        status, words = told(site.client.get(f"/api/bueros/{site.office}/regeldateien"))
        assert (status, words.startswith("Eine der Dateien lässt sich")) == (503, True)

        for file in (project.rules, project.file):
            file.unlink()
        status, words = told(site.client.get(f"/api/bueros/{site.office}/regeldateien"))
        assert (status, "keine Arbeitsregel" in words) == (409, True)
        assert site.get("regeln")["regeln"] == []
        assert site.client.get("/api/bueros/fehlt/regeldateien").status_code == 404

        project.project.rename(project.project.with_name("Weg"))
        until(site, lambda office: not office["gefunden"])
        assert told(site.client.get(f"/api/bueros/{site.office}/regeldateien"))[0] == 409


def test_a_board_that_cannot_be_read_takes_nothing(project: Project) -> None:
    with project.opened() as site:
        found = site.get("regeldateien")
        for file in project.home.glob(f"{NAME}*"):
            file.unlink()
        (project.home / NAME).write_text("kein Board", encoding="utf-8")
        assert site.post("regeldateien", wanted(found)).status_code == 503


@pytest.mark.parametrize("language", Language)
def test_in_the_demo_nothing_names_the_file_afterwards(language: Language) -> None:
    """Sekunde 165: Vorher stand dort auch, sie sei zu groß."""
    sources, clock = demo(165, language=language)
    with running(Building(sources, clock, Pace(publish=0.01))) as (client, _, _):
        site = Site(client, "mondhafen")
        before = until(site, lambda office: office["team"] is not None)
        assert before["regeldateien"]["uebernommen_am"] is None
        assert naming(client) == ["gross"]
        found = site.get("regeldateien")
        assert {each["regelt_buero"] for each in found["absaetze"]} == {
            *("rollen", "zugleich", "uebergabe", "meeting", "datei"),
            None,
        }
        assert any(each["am_board"] for each in found["absaetze"])
        assert {name for each in found["absaetze"] for name in each["fuer"]}
        assert site.post("regeldateien", wanted(found)).status_code == 200
        after = until(site, lambda office: office["regeldateien"] is None)
        assert after["team"]["rollentabelle"] is None
        end = time.monotonic() + 5
        while (named := naming(client)) != ["alte_regeln"]:
            assert time.monotonic() < end, named
            time.sleep(0.01)


@pytest.mark.parametrize("language", Language)
def test_the_demo_shows_rules_above_the_tasks_and_names_the_rest(language: Language) -> None:
    """Dort hängt noch nichts am Board, und `AUFGABEN.md` ist voll."""
    sources, clock = demo(0, with_board=False, language=language)
    with running(Building(sources, clock, Pace(publish=0.01))) as (client, _, _):
        site = Site(client, "mondhafen")
        until(site, lambda office: office["team"] is not None)
        found = site.get("regeldateien")
        marked = [each for each in found["absaetze"] if each["text"].startswith("**")]
        assert [(each["angehakt"], each["fuer"]) for each in marked] == [(True, [])]
        assert marked[0]["stellen"][0]["datei"] == "docs/team/AUFGABEN.md"
        [blender] = [each for each in found["absaetze"] if "Blender" in each["text"]][-1:]
        assert (blender["regelt_buero"], blender["angehakt"]) == (None, True)
        assert found["ausserdem"]["kopf"]
        assert len(found["ausserdem"]["abschnitte"]) == 5


def naming(client: httpx2.Client) -> list[str]:
    """Welche Arten von Warnungen die Datei nennen."""
    alerts = client.get("/api/stand").json()["fuer_dich"]
    return [each["id"].partition(":")[0] for each in alerts if "ABLAUF.md" in json.dumps(each)]
