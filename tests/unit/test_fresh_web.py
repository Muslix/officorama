"""Nach der Karte frisch weitermachen in der Vorführung, über echtes HTTP und von selbst."""

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any, Never

import httpx2
import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.readings import Fresh
from officorama.buero.ports.freshness import FreshNotes
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import Sources
from officorama.steuerung.domain.post import NotSteerableError
from tests.unit.test_app import HEADERS, running

DONE, ART = "mondhafen-industrie", "mondhafen-grafik"
READY = 110.0
"""Leveldesign hat Karte 14 abgegeben und ist frei. Karte 18 liegt bereit, wenn sie nichts braucht."""


class Pc:
    """Die Vorführung mit einer Uhr, die der Test stellt."""

    def __init__(self) -> None:
        self.now = READY
        self.sources, self.time = demo(clock=lambda: self.now)
        self.now += READY
        self.pace = Pace(freshen=0.01)

    @contextmanager
    def opened(self) -> Generator[httpx2.Client]:
        with running(Building(self.sources, self.time, self.pace)) as (client, _, _):
            token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
            client.headers |= HEADERS | {"X-Officorama-Kennzeichen": token}
            change: dict[str, object] = {"fassung": 1, "braucht": []}
            assert client.post("/api/bueros/mondhafen/karten/18", json=change).is_success
            until(lambda: shown(client)["frisch"], lambda one: not one or one["naechste"] == 18)
            yield client


@pytest.fixture
def pc() -> Pc:
    return Pc()


def office(client: httpx2.Client) -> dict[str, Any]:
    return client.get("/api/stand").json()["bueros"][0]


def shown(client: httpx2.Client, person: str = DONE) -> dict[str, Any]:
    [found] = [each for each in office(client)["personen"] if each["id"] == person]
    return found


def until[T](look: Callable[[], T], true: Callable[[T], object]) -> T:
    """Die Quellen werden erst danach neu gelesen."""
    end = time.monotonic() + 8
    while not true(found := look()):
        assert time.monotonic() < end, found
        time.sleep(0.01)
    return found


def go_on(client: httpx2.Client, person: str = DONE, *, fresh: bool = True) -> httpx2.Response:
    return client.post(f"/api/personen/{person}/weitermachen", json={"frisch": fresh})


def choose(client: httpx2.Client, way: str, below: int = 80_000, where: str = "mondhafen") -> int:
    choice = {"art": way, "unter": below}
    return client.post(f"/api/bueros/{where}/nach-der-karte", json=choice).status_code


def test_the_whole_way_from_one_card_to_the_next(pc: Pc) -> None:
    with pc.opened() as client:
        ready = shown(client)
        assert (
            ready["frisch"] | {"schritt": "bereit", "karte": 14, "naechste": 18}
            == (ready["frisch"])
        )
        assert go_on(client).status_code == 204
        assert go_on(client).status_code == 409  # Ein zweiter Klick tut nichts.
        until(lambda: shown(client), lambda one: one["frisch"]["schritt"] == "laeuft")
        pc.now += 1
        fresh = until(lambda: shown(client), lambda one: one["frisch"]["schritt"] == "frisch")
        assert (fresh["id"], fresh["rolle"], fresh["tisch"]) == (DONE, "Leveldesign", "industrie")
        assert fresh["kontext"]["tokens"] < 25_000 < fresh["frisch"]["tokens"]
        pc.now += 3
        busy = until(lambda: shown(client), lambda one: one["zustand"] == "arbeitet")
        assert busy["satz"] == "Liest die nächste Karte"
        card = client.get("/api/bueros/mondhafen/karten/18").json()
        assert (card["spalte"], card["hat"]["id"]) == ("in_arbeit", DONE)


def test_in_the_same_conversation_the_context_stays(pc: Pc) -> None:
    with pc.opened() as client:
        assert go_on(client, fresh=False).status_code == 204
        until(lambda: shown(client), lambda one: one["frisch"]["schritt"] == "weiter")
        pc.now += 3
        busy = until(lambda: shown(client), lambda one: one["zustand"] == "arbeitet")
        assert (busy["frisch"]["schritt"], busy["frisch"]["davor"]) == ("weiter", None)
        assert busy["kontext"]["tokens"] > 200_000


def test_refusals_say_what_is_missing(pc: Pc) -> None:
    with pc.opened() as client:
        assert go_on(client, "niemand").status_code == 404
        waits = go_on(client, "mondhafen-spiel")
        assert waits.status_code == 409
        assert waits.json()["detail"] == "Ihre Frage 11 an dich ist noch offen."
        assert go_on(client, ART).status_code == 409  # Sie hat keine Karte abgegeben.


def test_the_choice_of_an_office_counts_at_once(pc: Pc) -> None:
    pc.pace = Pace()
    with pc.opened() as client:
        assert office(client)["nach_der_karte"] == {"art": "fragen", "unter": 80_000}
        assert choose(client, "aus", 50_000) == 204
        now = until(lambda: office(client), lambda one: one["nach_der_karte"]["art"] == "aus")
        assert now["nach_der_karte"]["unter"] == 50_000
        assert shown(client)["frisch"] is None
        assert choose(client, "aus", where="niemand") == 404
        for wrong in (("immer", 5), ("aus", -1), ("aus", 1_000_001)):
            assert choose(client, *wrong) == 422


def test_alone_it_wakes_her_without_a_button(pc: Pc) -> None:
    with pc.opened() as client:
        assert choose(client, "von_selbst") == 204
        until(lambda: shown(client), lambda one: one["frisch"]["schritt"] == "laeuft")


class Broken(FreshNotes):
    def fresh(self, person: str) -> Fresh | None:
        return None

    def note_fresh(self, person: str, fresh: Fresh | None) -> Never:
        raise PermissionError


class Strange(FreshNotes):
    """Hier geht etwas schief, womit niemand rechnet."""

    calls = 0
    error: Exception = ZeroDivisionError()

    def fresh(self, person: str) -> Fresh | None:
        self.calls += 1
        raise self.error

    def note_fresh(self, person: str, fresh: Fresh | None) -> None:
        raise UnknownPersonError


def test_what_cannot_be_kept_does_not_happen(pc: Pc) -> None:
    pc.sources = replace(pc.sources, fresh_notes=Broken())
    with pc.opened() as client:
        assert go_on(client).status_code == 503
        assert shown(client)["frisch"]["schritt"] == "bereit"


def test_whoever_just_left_cannot_be_woken(pc: Pc, monkeypatch: pytest.MonkeyPatch) -> None:
    def gone(*_: object) -> Never:
        raise NotSteerableError

    controls = pc.sources.controls
    assert controls
    monkeypatch.setattr(controls, "clear", gone)
    with pc.opened() as client:
        assert go_on(client).status_code == 409


def test_an_error_nobody_expects_does_not_end_it_and_is_logged_once(
    pc: Pc, caplog: pytest.LogCaptureFixture
) -> None:
    strange = Strange()
    sources: Sources = replace(pc.sources, fresh_notes=strange)
    pc.sources = sources
    with pc.opened() as client:
        assert choose(client, "von_selbst") == 204
        until(lambda: strange.calls, lambda calls: calls >= 3)
    said = [each for each in caplog.records if "Weitermachen nach der Karte" in each.message]
    assert len(said) == 1
