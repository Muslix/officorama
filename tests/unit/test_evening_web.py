"""Feierabend in der Vorführung, über echtes HTTP und von selbst (docs/adr/0049)."""

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any, Never

import httpx2
import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.evening import Evenings
from officorama.steuerung.domain.post import LONGEST_TEXT, NotSteerableError
from tests.unit.test_app import HEADERS, running

START = 110.0
PLAN = {
    "text": "Für heute ist Feierabend.",
    "text_leitung": "Verteil nichts Neues mehr.",
    "minuten": 30,
    "nach_hause": True,
}
GRAFIK = "mondhafen-grafik"


class Pc:
    """Die Vorführung mit einer Uhr, die der Test stellt."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sources, self.time = demo(clock=lambda: self.now)
        self.now = START

    @contextmanager
    def opened(self) -> Generator[httpx2.Client]:
        building = Building(self.sources, self.time, Pace(freshen=0.01))
        with running(building) as (client, _, _):
            token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
            client.headers |= HEADERS | {"X-Officorama-Kennzeichen": token}
            yield client


@pytest.fixture
def pc() -> Pc:
    return Pc()


def office(client: httpx2.Client) -> dict[str, Any]:
    return client.get("/api/stand").json()["bueros"][0]


def way(client: httpx2.Client, person: str = GRAFIK) -> dict[str, Any]:
    [found] = [each["heimweg"] for each in office(client)["personen"] if each["id"] == person]
    return found or {"stufe": None}


def until[T](look: Callable[[], T], true: Callable[[T], object]) -> T:
    """Die Quellen werden erst danach neu gelesen."""
    end = time.monotonic() + 8
    while not true(found := look()):
        assert time.monotonic() < end, found
        time.sleep(0.01)
    return found


def letters(client: httpx2.Client) -> list[dict[str, Any]]:
    [found] = [each for each in office(client)["personen"] if each["id"] == GRAFIK]
    return found["post"]


def begin(
    client: httpx2.Client, *people: str, where: str = "mondhafen", **other: Any
) -> httpx2.Response:
    plan = PLAN | {"personen": people or (GRAFIK,)} | other
    return client.post(f"/api/bueros/{where}/feierabend", json=plan)


def call_off(client: httpx2.Client, where: str = "mondhafen") -> int:
    return client.post(f"/api/bueros/{where}/feierabend/ende").status_code


def choose(client: httpx2.Client, kind: str, person: str = GRAFIK) -> httpx2.Response:
    return client.post(f"/api/personen/{person}/feierabend", json={"art": kind})


def send_home(client: httpx2.Client, person: str = GRAFIK) -> httpx2.Response:
    return client.post(f"/api/personen/{person}/nach-hause")


def test_from_the_message_to_an_empty_desk(pc: Pc) -> None:
    with pc.opened() as client:
        assert begin(client).status_code == 204
        assert begin(client).status_code == 204  # Der zweite Klick tut nichts.
        until(lambda: way(client), lambda one: one["stufe"] == "macht_fertig")
        assert office(client)["feierabend"] == {
            "seit": office(client)["feierabend"]["seit"],
            "nach_hause": True,
            "vorbei": None,
            "meeting": None,
        }
        seen = {"macht_fertig"}
        end = pc.now + 60
        while (stage := way(client)["stufe"]) != "zu_hause":
            seen.add(stage)
            assert pc.now < end, way(client)
            pc.now += 0.25
            time.sleep(0.05)
        assert seen >= {"macht_fertig", "schreibt_uebergabe", "geht"}
        until(lambda: office(client)["feierabend"], lambda evening: evening["vorbei"])
        assert call_off(client) == 204
        until(lambda: office(client), lambda one: one["feierabend"] is None)


def test_carrying_on_stops_whoever_is_just_leaving(pc: Pc) -> None:
    with pc.opened() as client:
        # Auf die Leitung wartet noch jemand, sonst wäre er vorbei, sobald Grafik geht.
        assert begin(client, GRAFIK, "mondhafen-leitung").status_code == 204
        end = pc.now + 60
        while way(client)["stufe"] != "geht":
            assert pc.now < end, way(client)
            pc.now += 0.25
            time.sleep(0.05)
        assert call_off(client) == 204
        until(lambda: way(client), lambda one: not one["geht"])
        pc.now += 3
        time.sleep(0.2)
        [found] = [each for each in office(client)["personen"] if each["id"] == GRAFIK]
        assert found["zustand"] != "weg"


def test_an_office_opened_again_can_begin_its_evening_anew(pc: Pc) -> None:
    with pc.opened() as client:
        assert begin(client).status_code == 204
        until(lambda: office(client)["feierabend"], bool)
        folder = office(client)["ordner"]
        assert client.post("/api/bueros/mondhafen/schliessen").status_code == 204
        until(lambda: client.get("/api/stand").json()["bueros"], lambda all: folder not in str(all))
        assert client.post("/api/bueros", json={"ordner": folder}).json() == {"id": "mondhafen"}

        def again() -> dict[str, Any] | None:
            offices = client.get("/api/stand").json()["bueros"]
            return next((each for each in offices if each["id"] == "mondhafen"), None)

        until(again, lambda one: one and one["personen"] and one["feierabend"] is None)
        assert begin(client).status_code == 204
        until(again, lambda one: one and one["feierabend"])


def test_the_user_decides_about_whoever_takes_longer(pc: Pc) -> None:
    with pc.opened() as client:
        assert choose(client, "ohne").status_code == 409
        # Auf die Leitung wartet noch jemand, sonst wäre er mit „ohne“ vorbei.
        assert begin(client, GRAFIK, "mondhafen-leitung").status_code == 204
        until(lambda: way(client), lambda one: one["stufe"])
        assert choose(client, "ohne").status_code == 204
        until(lambda: way(client), lambda one: one["stufe"] == "ohne")
        assert choose(client, "mehr_zeit").status_code == 204
        until(lambda: way(client), lambda one: one["stufe"] != "ohne")
        assert choose(client, "sofort").status_code == 422
        assert choose(client, "ohne", "niemand").status_code == 404


def test_refusals_say_why(pc: Pc) -> None:
    with pc.opened() as client:
        assert begin(client, "niemand").status_code == 409
        assert begin(client, where="werft").status_code == 404
        assert call_off(client, "werft") == 404
        assert send_home(client, "niemand").status_code == 404
        busy = send_home(client, "mondhafen-spiel")
        assert busy.status_code == 409
        assert busy.json()["detail"]


@pytest.mark.parametrize(
    "wrong",
    [
        {"minuten": 4},
        {"minuten": 241},
        {"text": "  "},
        {"text_leitung": "x" * (LONGEST_TEXT + 1)},
        {"text": 5},
    ],
)
def test_what_nobody_could_deliver_is_refused(pc: Pc, wrong: dict[str, Any]) -> None:
    with pc.opened() as client:
        assert begin(client, **wrong).status_code == 422
        assert office(client)["feierabend"] is None


def test_what_cannot_be_kept_does_not_happen(pc: Pc, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_: object) -> Never:
        raise PermissionError

    monkeypatch.setattr(Evenings, "_keep", full)
    with pc.opened() as client:
        assert begin(client).status_code == 503


def test_whoever_just_left_cannot_be_sent(pc: Pc, monkeypatch: pytest.MonkeyPatch) -> None:
    def gone(*_: object) -> Never:
        raise NotSteerableError

    monkeypatch.setattr(Evenings, "leave", gone)
    with pc.opened() as client:
        assert send_home(client).status_code == 409


def test_a_message_taken_back_in_time_takes_her_out(pc: Pc) -> None:
    pc.now = 20.0  # Da arbeitet sie, und die Nachricht liegt noch bis zum nächsten Schritt.
    with pc.opened() as client:
        assert begin(client).status_code == 204
        [letter] = until(
            lambda: [each["id"] for each in letters(client) if each["text"] == PLAN["text"]], bool
        )
        taken = client.post(f"/api/personen/{GRAFIK}/nachrichten/{letter}/zurueckziehen")
        assert taken.status_code == 204
        until(lambda: office(client), lambda one: one["feierabend"] is None)


def test_where_nothing_can_be_kept_there_is_no_evening(pc: Pc) -> None:
    pc.sources = replace(pc.sources, attachments=None)
    with pc.opened() as client:
        assert begin(client).status_code == 404


def test_the_user_has_read_that_several_do_not_go(pc: Pc, monkeypatch: pytest.MonkeyPatch) -> None:
    """Das merkt sich der Feierabend, nicht die Liste der Warnungen."""
    monkeypatch.setattr(Evenings, "let_go", lambda _, notice: notice == "geht_nicht:hafen")  # pyright: ignore[reportUnknownArgumentType, reportUnknownLambdaType]
    with pc.opened() as client:
        assert client.post("/api/warnungen/geht_nicht:hafen/verstanden").status_code == 204
        assert client.post("/api/warnungen/geht_nicht:werft/verstanden").status_code == 404
