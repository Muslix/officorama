"""Terminals zeigen, verstecken und wählen, wie neue beginnen, über echtes HTTP."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import httpx2
import pytest

from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.own_terminals import OwnTerminals
from officorama.buero.application.building import Building
from officorama.steuerung.application.backstage import Backstage
from officorama.steuerung.domain.background import Terminal
from officorama.steuerung.ports.terminals import Background
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.terminals import FakeOrders, FakeTerminals
from tests.unit.test_app import HEADERS, running


class Pc:
    def __init__(self, home: Path) -> None:
        self.computer, orders = FakeTerminals(), FakeOrders()
        for number in (1, 2):
            orders.write(f"k-{number}", "", [], "", None, Background("s", NOON, None, "Ende"))
            orders.reports(f"k-{number}", window=number, held=True)
            self.computer.consoles[number] = False
        self.world = FakeWorld()
        self.world.people.answer = (
            person("p1", terminal=Terminal("k-1", False, NOON)),
            person("p2"),
        )
        backstage = Backstage(orders, self.computer, lambda: NOON)
        self.file = home / "einstellungen.json"
        self.terminals = OwnTerminals(Settings(home), backstage)

    @contextmanager
    def page(self) -> Generator[httpx2.Client]:
        sources = replace(self.world.sources(), terminals=self.terminals)
        with running(Building(sources, lambda: NOON)) as (client, _, _):
            token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
            client.headers.update(HEADERS | {"X-Officorama-Kennzeichen": token})
            yield client


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def test_one_terminal_is_shown_and_hidden_again(pc: Pc) -> None:
    with pc.page() as client:
        shown = client.post("/api/personen/p1/fenster")
        assert (shown.status_code, shown.json()) == (200, {"reiter": None})
        assert (pc.computer.consoles, pc.computer.front) == ({1: True, 2: False}, 1)
        assert client.post("/api/personen/p1/verstecken").status_code == 204
        assert pc.computer.consoles == {1: False, 2: False}
        # Ein Fenster, das der Nutzer selbst öffnete, bleibt, wie es ist.
        assert client.post("/api/personen/p2/verstecken").status_code == 503


def test_all_terminals_at_once(pc: Pc) -> None:
    with pc.page() as client:
        assert client.get("/api/terminals").json() == {"hintergrund": True, "versteckt": 2}
        assert client.post("/api/terminals/zeigen").json() == {"anzahl": 2}
        assert client.get("/api/terminals").json()["versteckt"] == 0
        assert client.post("/api/terminals/verstecken").json() == {"anzahl": 2}


def test_the_choice_is_kept(pc: Pc) -> None:
    with pc.page() as client:
        assert client.post("/api/terminals", json={"hintergrund": False}).status_code == 204
        assert client.get("/api/terminals").json()["hintergrund"] is False
        pc.file.write_text("{", encoding="utf-8")
        refused = client.post("/api/terminals", json={"hintergrund": True})
        assert refused.status_code == 503
        assert "speichern" in refused.json()["detail"]
