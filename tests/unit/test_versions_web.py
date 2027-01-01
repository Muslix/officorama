"""`/api/fassung` über echtes HTTP, und dass während des Wechsels niemand startet."""

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Any

import httpx2
import pytest
from fastapi.routing import APIRoute

from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_versions import NEWER, NOW, OLDER, demo_updating
from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.adapters.web_versions import version_routes
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.starting import ON_THE_WAY
from officorama.buero.application.versioning import Doorway, Versioning
from officorama.buero.domain.known_settings import LOOK_FOR_UPDATES
from officorama.buero.domain.readings import Condition
from officorama.buero.domain.starting import SwitchingError
from officorama.fassung.application.updating import Updating
from officorama.fassung.domain.updating import Loss, Notes, Outcome, Previous, Report
from tests.unit.language import german
from tests.unit.offices import NOON, person
from tests.unit.test_app import running
from tests.unit.test_diagnosis_web import allowed
from tests.unit.test_mustering import Stage
from tests.unit.test_starting import talk
from tests.unit.test_updating import NEW, Bench
from tests.unit.test_wire import differences, example


def demonstration(*, new_release: bool = True) -> Building:
    return Building(*demo(standing_at=62, new_release=new_release), pace=Pace(publish=0.01))


def quickly(newer: bool = True) -> Building:
    """Dieselbe Vorführung, aber ohne Pausen."""
    sources, now = demo(standing_at=62)
    updating = demo_updating(now, newer, german, lambda work: work(), lambda _: None)
    return Building(replace(sources, updating=updating), now, pace=Pace(publish=0.01))


def eventually(look: Callable[[], Any], wanted: Callable[[Any], object]) -> Any:
    ends = time.monotonic() + 10
    while not wanted(found := look()):
        assert time.monotonic() < ends, found
        time.sleep(0.01)
    return found


def test_the_answers_look_like_the_examples_in_the_spec() -> None:
    with running(demonstration()) as (client, _, _):
        client.get("/api/fassung")
        seen = eventually(lambda: client.get("/api/fassung").json(), lambda it: it["neu"])
        lost = client.get("/api/fassung/zurueck").json()
    assert list(differences(example("/api/fassung"), seen)) == []
    assert list(differences(example("/api/fassung/zurueck"), lost)) == []


def test_the_demo_has_nothing_new_by_itself() -> None:
    with running(quickly(newer=False)) as (client, _, _):
        client.get("/api/fassung")
        seen = client.get("/api/fassung").json()
    assert (seen["laeuft"], seen["neu"], seen["hindernis"]) == (NOW, None, None)
    assert seen["nachgesehen"]


def test_update_and_back_in_the_demo() -> None:
    with running(quickly()) as (client, _, thread):
        headers = allowed(client)

        def presses(what: str, **body: str) -> httpx2.Response:
            return client.post(f"/api/fassung/{what}", json=body, headers=headers)

        assert presses("nachsehen").status_code == 204
        first = client.get("/api/fassung").json()
        assert (first["laeuft"], first["neu"]["version"]) == (NOW, NEWER)
        assert first["vorige"]["version"] == OLDER
        assert len(first["neu"]["neues"]) == 3
        assert presses("spaeter", version=NEWER).status_code == 204
        assert client.get("/api/fassung").json()["neu"]["spaeter"] is True

        assert presses("aktualisieren", version=NEWER).status_code == 204
        after = client.get("/api/fassung").json()
        assert (after["laeuft"], after["neu"], after["arbeit"]) == (NEWER, None, None)
        assert (after["ergebnis"]["gelungen"], after["ergebnis"]["zurueck"]) == (True, False)
        assert after["ergebnis"]["text"].startswith(f"{NEWER} läuft.")
        assert after["vorige"]["version"] == NOW
        assert presses("verstanden").status_code == 204
        assert client.get("/api/fassung").json()["ergebnis"] is None

        assert presses("zurueck", version=NOW).status_code == 204
        back = client.get("/api/fassung").json()
        assert (back["laeuft"], back["vorige"], back["neu"]["spaeter"]) == (NOW, None, True)
        assert back["ergebnis"]["text"] == f"{NOW} läuft wieder."
        assert back["ergebnis"]["zurueck"] is True
        # Eine zweite Rückkehr gibt es nicht.
        refused = presses("zurueck", version=NOW)
        assert (refused.status_code, refused.json()["detail"]) == (
            409,
            "Es gibt keine Version, zu der es zurückgeht.",
        )
        assert client.get("/api/fassung/zurueck").status_code == 409
        # Die Vorführung bleibt dabei offen.
        assert thread.is_alive()


def test_without_updating_there_is_no_route() -> None:
    with running(Building(not_connected(), lambda: NOON)) as (client, _, _):
        assert client.get("/api/fassung").status_code == 404


def test_whoever_switched_it_off_is_not_asked_for() -> None:
    sources, now = demo(standing_at=62)
    assert sources.settings
    sources.settings.keep({LOOK_FOR_UPDATES: False})
    building = Building(sources, now, pace=Pace(publish=0.01))
    with running(building) as (client, _, _):
        assert client.get("/api/fassung").json()["nachgesehen"] is None


class Asked:
    """Der Weg vom Knopf bis zum Umschalten, mit allem Vorbereitenden als Attrappe."""

    def __init__(self) -> None:
        self.stage, self.bench = Stage(), Bench()
        updating: Updating = self.bench.updating
        self.versioning = Versioning(updating, self.stage.starting, self.stage.mustering, None)
        self.bench.looks()

    def shown(self) -> Any:
        return self.route("/fassung")

    def route(self, path: str) -> Any:
        """Was `GET` darauf sagt."""
        router = version_routes(self.versioning, lambda: None, german)
        [found] = [
            each
            for each in router.routes
            if isinstance(each, APIRoute) and each.path == path and "GET" in (each.methods or ())
        ]
        return found.endpoint()


@pytest.mark.parametrize("why", list(Outcome))
def test_the_page_says_how_it_ended(why: Outcome) -> None:
    asked = Asked()
    asked.bench.workshop.kept = Notes(report=Report("v0.12.0", NEW, False, why))
    told = asked.shown()["ergebnis"]
    assert told["gelungen"] is False
    assert told["text"].startswith(f"Der Wechsel zu {NEW} hat nicht geklappt: ")
    assert told["text"].endswith("Es läuft wieder v0.12.0.")


def test_the_page_says_how_far_it_is_and_why_not() -> None:
    asked = Asked()
    asked.bench.later = []
    asked.versioning.update(NEW, lambda: None)
    assert asked.shown()["arbeit"] == {"version": NEW, "schritt": "laden", "fehler": None}
    asked.bench.workshop.fails["load"] = RuntimeError("Krach")
    asked.bench.later[0]()
    assert asked.shown()["arbeit"]["fehler"].startswith("Dabei ging etwas schief.")


def test_every_loss_has_a_sentence() -> None:
    asked = Asked()
    asked.bench.workshop.kept = Notes(previous=Previous("v0.11.0", NOON))
    names = ("board.db", "verlauf.db", "einstellungen.json")
    losses = [Loss(name, 1 if name == "board.db" else None) for name in names]
    asked.bench.workshop.losses = lambda: losses
    told = asked.route("/fassung/zurueck")["verloren"]
    assert told[0].startswith("1 Änderung am Board:")
    assert told[1:] == [
        "Der Verlauf seit dem Update.",
        "Einstellungen, die du seit dem Update geändert hast.",
    ]


def test_while_switching_nobody_starts_and_nobody_is_left_behind() -> None:
    stage = Stage()
    door = Doorway(stage.starting, stage.mustering)
    stage.starting.start("hafen", "Spiel")
    assert door.shut() is False
    stage.starting.start("hafen", "Grafik")  # Die Tür blieb offen.
    stage.comes("Spiel")
    stage.comes("Grafik")
    assert door.shut() is True
    with pytest.raises(SwitchingError):
        stage.starting.start("hafen", "Tester")
    door.open()
    stage.starting.start("hafen", "Tester")


def test_a_team_that_arrives_one_by_one_is_waited_for() -> None:
    stage = Stage()
    door = Doorway(stage.starting, stage.mustering)
    stage.begin("Spiel", "Grafik")
    assert door.shut() is False
    for role in ("Spiel", "Grafik"):
        stage.step()
        stage.comes(role)
        stage.step()
    assert door.shut() is True


def test_whoever_starts_without_a_role_counts_for_a_while() -> None:
    stage = Stage()
    door = Doorway(stage.starting, stage.mustering)
    gone = person("p-1", role=None, condition=Condition.AWAY)
    stage.people = (gone,)
    stage.starts.talks = (talk("p-1"),)
    stage.starting.resume("p-1")
    assert door.shut() is False
    stage.now += ON_THE_WAY - timedelta(seconds=1)
    assert door.shut() is False
    stage.now += timedelta(seconds=1)
    assert door.shut() is True


def test_a_start_from_the_page_hears_why_not() -> None:
    building = quickly()
    assert building.starting.shut() is True
    with running(building) as (client, _, _):
        office = client.get("/api/stand").json()["bueros"][0]["id"]
        answer = client.post(
            f"/api/bueros/{office}/sitzungen",
            json={"rolle": "Grafik"},
            headers=allowed(client),
        )
    assert answer.status_code == 409, answer.text
    assert answer.json()["detail"].startswith("Das Büro wechselt gerade die Version.")
