"""Aufholen und die Hinweise auf den Hauptbranch in der Vorführung, über echtes HTTP: mit dem
eigenen Takt des Büros und einer Uhr, die der Test stellt (Spec 3.4 und 5)."""

import time
from collections.abc import Callable, Generator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.buero.adapters import demo_merging
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_branches import DemoBranches
from officorama.buero.application.building import Building, Pace
from officorama.git.domain.branches import RepositoryError
from officorama.shared.language import sentence
from tests.unit.repo import BEGIN
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_branches_web import Pc
from tests.unit.test_git_branches import Harbour
from tests.unit.test_merging_web import Pc as MergingPc

CALM = 108
A_DAY = 180
"""So lange dauert das Drehbuch."""
OFFICE = "mondhafen"
CONTAINER, KAI, FOG = "karte-9-container", "karte-8-anlegen", "nebel"


class Show:
    """Die Vorführung, deren Uhr nur geht, wenn der Test es will."""

    site: Site

    def __init__(self) -> None:
        self.elapsed = 0.0
        self.sources, at = demo(clock=lambda: self.elapsed)
        self.elapsed = CALM
        self.building = Building(self.sources, at, Pace(publish=0.01, dispatch=0.02))

    def office(self) -> dict[str, Any]:
        offices = self.site.client.get("/api/stand").json()["bueros"]
        return next(each for each in offices if each["id"] == OFFICE)

    def queue(self) -> list[tuple[str, str]]:
        return [(each["branch"], each["stand"]) for each in self.office()["git"]["aufholen"]]

    def runs_until(self, seen: Callable[[], object], latest: float = 30) -> None:
        end = self.elapsed + latest
        while not seen():
            assert self.elapsed < end, self.queue()
            self.elapsed += 0.25
            time.sleep(0.05)

    def letters(self, beginning: str) -> dict[str, list[str]]:
        found = {
            each.name: [one.text for one in each.letters if one.text.startswith(beginning)]
            for each in self.sources.people.read().value
        }
        return {name: texts for name, texts in found.items() if texts}


@pytest.fixture
def show(monkeypatch: pytest.MonkeyPatch) -> Generator[Show]:
    monkeypatch.setattr(demo_merging, "A_STEP", 0.05)
    show = Show()
    with running(show.building) as (client, _, _):
        show.site = Site(client, OFFICE)
        until(lambda: show.building.trailing and show.building.trailing.drift(OFFICE))
        yield show


def until(seen: Callable[[], object]) -> None:
    end = time.monotonic() + 10
    while not seen():
        assert time.monotonic() < end
        time.sleep(0.02)


def test_two_branches_catch_up_one_after_the_other(show: Show) -> None:
    needs = {each["name"]: each["aufholen"] for each in show.site.get("git")["branches"]}
    assert (needs[KAI], needs[CONTAINER], needs["kran"], needs["webseite"]) == (
        "noetig",
        "moeglich",
        None,
        None,
    )
    assert show.site.post("git/aufholen", {"branches": [FOG, KAI]}).status_code == 204
    # Zuerst der, auf den mehr Karten warten.
    until(lambda: show.queue() == [(KAI, "gebeten"), (FOG, "wartet")])
    [turn, _] = show.office()["git"]["aufholen"]
    assert (turn["wer"], turn["grund"], turn["karten"]) == ("Kräne steuern", None, 1)
    show.runs_until(lambda: show.queue() == [(FOG, "gebeten")])
    show.runs_until(lambda: show.queue() == [])
    asked = show.letters("Aufholen, vom Büro")
    assert {name: len(texts) for name, texts in asked.items()} == {
        "Kräne steuern": 1,
        "Grafik": 1,
    }
    look = show.site.get("git")
    now = {each["name"]: each["aufholen"] for each in look["branches"]}
    assert "noetig" not in (now[KAI], now[FOG])
    assert f"Merge branch 'main' into {KAI}" in [each["titel"] for each in look["commits"]]
    show.elapsed += A_DAY  # Der Tag beginnt von vorn: Er liegt wieder zurück.
    again = {each["name"]: each["aufholen"] for each in show.site.get("git")["branches"]}
    assert again[KAI] == "moeglich"


def test_the_hint_reaches_only_who_changes_the_same_file(show: Show) -> None:
    assert show.site.post("karten/9/zusammenfuehren", {}).status_code == 204
    head = "Hinweis vom Büro, keine Anweisung"
    show.runs_until(lambda: show.letters(head), 120)
    [(name, [hint])] = show.letters(head).items()
    [person] = [each for each in show.sources.people.read().value if each.name == name]
    assert person.role == "Industrie"
    assert "Karte 9" in hint
    assert "game/industrie/kiste.gd" in hint
    assert "container.gd" not in hint


def test_what_cannot_be_asked_says_why(show: Show, monkeypatch: pytest.MonkeyPatch) -> None:
    answer = show.site.post("git/aufholen", {"branches": ["webseite"]})
    assert (answer.status_code, answer.json()["detail"]) == (
        409,
        "Hier gibt es gerade nichts aufzuholen",
    )
    assert replace(show.site, office="weg").post("git/aufholen", {}).status_code == 404
    assert replace(show.site, office="weg").post("git/aufholen/abbrechen").status_code == 404

    def broken(*_: object) -> None:
        raise RepositoryError(sentence("git.no_repository"))

    with monkeypatch.context() as patch:
        patch.setattr(DemoBranches, "overview", broken)
        assert show.site.post("git/aufholen", {}).status_code == 503


def test_all_that_need_it_and_ended_again(show: Show) -> None:
    assert show.site.post("git/aufholen", {}).status_code == 204
    look = show.site.get("git")["branches"]
    due = {each["name"] for each in look if each["aufholen"] == "noetig"}
    assert {branch for branch, _ in show.queue()} == due
    until(lambda: "gebeten" in [stage for _, stage in show.queue()])
    assert show.site.post("git/aufholen/abbrechen").status_code == 204
    until(lambda: show.queue() == [])


def test_with_old_readings_nobody_is_bothered(own_settings: Path) -> None:
    """Und ohne Board gibt es zwar Hinweise, aber keine Reihe."""
    pc = Pc(Harbour(own_settings / "Hafen"))
    pc.git.interval = 0.01
    sources = replace(pc.world.sources(), checkouts=pc.git, git=pc.git)
    building = Building(sources, lambda: BEGIN, Pace(publish=0.01, dispatch=0.01))
    with running(building) as (client, _, _):
        until(lambda: building.trailing and building.trailing.drift("hafen"))
        pc.world.people.answer = OSError("kaputt")
        time.sleep(0.2)
        assert client.get("/api/stand").json()["bueros"][0]["git"]["aufholen"] == []
        assert Site(client).post("git/aufholen", {}).status_code == 404


def test_when_the_local_main_branch_lags_the_button_is_there_all_the_same(tmp_path: Path) -> None:
    """Das Büro führt zusammen und pusht, der Hauptordner kommt nicht nach (ADR 0063)."""
    pc = MergingPc(tmp_path)
    yard = pc.yard
    yard.branch("licht", ("licht.gd", "1"))
    start = yard.head()
    for minute in range(31):
        yard.commit("kai.gd", str(minute), minute)
    yard.git("push", "--quiet", "origin", "main")
    yard.git("reset", "--quiet", "--hard", start)
    with pc.open() as site:
        branches = {each["name"]: each for each in site.get("git")["branches"]}
        assert [branches["licht"][key] for key in ("hinter", "aufholen")] == [0, "noetig"]
        assert site.post("git/aufholen", {"branches": ["licht"]}).status_code == 204
        until(lambda: site.client.get("/api/stand").json()["bueros"][0]["git"]["aufholen"])
        [turn] = site.client.get("/api/stand").json()["bueros"][0]["git"]["aufholen"]
        assert (turn["branch"], turn["stand"]) == ("licht", "wartet")
