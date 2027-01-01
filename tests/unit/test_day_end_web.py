"""Ein ganzer Abend mit Meeting in der Vorführung, über echtes HTTP, und der nächste Morgen
(docs/adr/0069)."""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import httpx2
import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.day_ending import DayEnding
from officorama.buero.domain.offices import NoFolderError
from officorama.buero.domain.starting import NoStartsError
from officorama.shared.language import Language
from tests.rounds import Rounds
from tests.unit.test_app import HEADERS, running
from tests.unit.test_evening_web import PLAN, office, until

CARRY_ON = "/api/bueros/mondhafen/weitermachen"
BEGIN = 101.0
"""So ist das Meeting nach dem aus dem Drehbuch und noch vor dem Ende des Tages vorbei."""
SKIP = "/api/bueros/mondhafen/feierabend/meeting/ausfallen"


@pytest.fixture
def rounds(monkeypatch: pytest.MonkeyPatch) -> Rounds:
    return Rounds(monkeypatch)


class Pc:
    """Die Vorführung mit einer Uhr, die der Test stellt."""

    def __init__(self, rounds: Rounds, **choices: Any) -> None:
        self.now = 0.0
        self.rounds = rounds
        self.sources, self.time = demo(clock=lambda: self.now, **choices)
        self.now = BEGIN

    @contextmanager
    def opened(self) -> Generator[httpx2.Client]:
        pace = Pace(freshen=0.01, meeting=0.05, muster=0.01)
        with running(Building(self.sources, self.time, pace)) as (client, _, _):
            token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
            client.headers |= HEADERS | {"X-Officorama-Kennzeichen": token}
            yield client

    def runs(
        self, client: httpx2.Client, true: Callable[[dict[str, Any]], object], latest: float
    ) -> dict[str, Any]:
        while not true(found := office(client)):
            assert self.now < latest, found["feierabend"]
            self.now += 1
            self.rounds.settle(evening=found["feierabend"] is not None)
        return found


def everyone(client: httpx2.Client, **other: Any) -> None:
    people = [f"mondhafen-{key}" for key in ("leitung", "spiel", "grafik")]
    plan = PLAN | {"personen": people} | other
    answer = client.post("/api/bueros/mondhafen/feierabend", json=plan)
    assert answer.status_code == 204, answer.text


def page(client: httpx2.Client, **asked: str) -> dict[str, Any]:
    return client.get("/api/bueros/mondhafen/tagesabschluss", params=asked).json()


def stage(place: dict[str, Any]) -> str | None:
    evening: dict[str, Any] = place["feierabend"] or {"meeting": None}
    return evening["meeting"] and evening["meeting"]["stufe"]


def way_of(place: dict[str, Any], key: str) -> dict[str, Any]:
    """Wie weit jemand auf dem Heimweg ist."""
    [found] = [each for each in place["personen"] if each["id"] == f"mondhafen-{key}"]
    return found["heimweg"]


@pytest.mark.parametrize(
    ("language", "board", "step"),
    [
        (
            Language.GERMAN,
            True,
            "Ihn bei Nacht im Spiel ansehen und die Farbe des Lichts festlegen.",
        ),
        (
            Language.ENGLISH,
            False,
            "Look at it in the game at night and settle the colour of the light.",
        ),
    ],
)
def test_from_the_meeting_to_the_next_morning(
    rounds: Rounds, language: Language, board: bool, step: str
) -> None:
    pc = Pc(rounds, language=language, with_board=board)
    with pc.opened() as client:
        place = until(lambda: office(client), lambda one: one["team"] and one["team"]["meeting"])
        assert place["team"]["meeting"]["grund"]
        assert (place["tagesabschluss"], page(client)) == (None, {"tage": [], "abschluss": None})
        assert client.post(CARRY_ON).status_code == 409
        everyone(client, meeting=True)
        assert client.post(CARRY_ON).status_code == 409
        place = pc.runs(client, lambda one: stage(one) == "prueft", 150)
        before = place["team"]["rueckblick"]["nummer"]
        pc.runs(client, lambda one: stage(one) == "gehalten", 178)
        assert office(client)["team"]["rueckblick"]["nummer"] == before + 1

        # In ihrem Ordner arbeiten noch andere: Ob dort etwas ihr gehört, sagt nur der Nutzer.
        pc.runs(client, lambda one: way_of(one, "leitung")["stufe"] == "fertig", 165)
        assert client.post("/api/personen/mondhafen-leitung/nach-hause").status_code == 204
        pc.runs(client, lambda one: one["feierabend"]["vorbei"], 172)
        place = until(lambda: office(client), lambda one: one["tagesabschluss"]["fertig"])
        assert len(place["tagesabschluss"]["weiter"]) == 3
        [own] = place["tagesabschluss"]["modelle"]
        assert own["person"] == "mondhafen-grafik"
        assert (own["modell"], own["aufwand"]) == ("claude-opus-5-6", "xhigh")

        end = page(client)["abschluss"]
        assert (end["meeting"]["stufe"], end["fertig"]) == ("gehalten", True)
        assert not end["meeting"]["aenderung"]  # Erst wenn der Nutzer ja sagt.
        # Ohne fertige Karten gäbe es keinen Wert davor, also auch keinen Vorschlag.
        assert any("main" in each for each in end["fragen"]) is board
        assert any(each["schritt"].startswith(step) for each in end["weiter"])
        assert not any(each["fehlt"] for each in end["weiter"])
        assert bool(end["geschafft"]) is board  # Was in der Datei fertig ist, zählt nicht.
        assert end["verbrauch"] > 0
        assert page(client, tag=end["tag"])["abschluss"] == end
        assert page(client, tag="2026-01-01") == {"tage": [end["tag"]], "abschluss": None}

        pc.now = 180.2
        until(lambda: office(client), lambda one: one["feierabend"] is None or not one["personen"])
        assert client.post(CARRY_ON).status_code == 204
        assert client.post(CARRY_ON).status_code == 409  # Der zweite Klick startet niemanden.
        coming = until(lambda: office(client), lambda one: one["teamstart"])["teamstart"]
        assert len(coming["mitglieder"]) == 3

        def first_words(place: dict[str, Any]) -> list[str]:
            return [each["post"][0]["text"] for each in place["personen"] if each["post"]]

        place = pc.runs(client, first_words, 300)
        # Der ganze Text samt Schritt und Änderung: `test_day_ending.py`.
        assert first_words(place)[0].startswith(("Guten Morgen.", "Good morning."))
        assert office(client)["feierabend"] is None


def test_without_a_role_and_without_cards_the_handover_is_at_the_board_too(rounds: Rounds) -> None:
    pc = Pc(rounds, with_board=False)
    with pc.opened() as client:
        plan = PLAN | {"personen": ["vereinsseite-startseite"], "meeting": False}
        answer = client.post("/api/bueros/vereinsseite/feierabend", json=plan)
        assert answer.status_code == 204, answer.text

        def end() -> dict[str, Any]:
            return client.get("/api/bueros/vereinsseite/tagesabschluss").json()["abschluss"] or {}

        # Den Abend begrenzt die Uhr der Vorführung: Unter Last dauert er in echt auch länger.
        while not end().get("fertig") and pc.now < 178:
            pc.now += 1
            rounds.settle(evening=True)
        [step] = until(end, lambda one: one.get("fertig"))["weiter"]
        assert (step["rolle"], step["fehlt"]) == (None, False)
        assert step["schritt"].startswith("Fertig ist, was committet ist")


def test_the_evening_runs_without_a_place_to_keep_the_page(rounds: Rounds) -> None:
    pc = Pc(rounds)
    pc.sources = replace(pc.sources, day_ends=None)
    with pc.opened() as client:
        everyone(client)
        until(lambda: office(client), lambda one: one["feierabend"])
        assert client.get("/api/bueros/mondhafen/tagesabschluss").status_code == 404
        assert office(client)["tagesabschluss"] is None


def test_the_user_skips_the_meeting_halfway(rounds: Rounds) -> None:
    pc = Pc(rounds)
    with pc.opened() as client:
        everyone(client, meeting=True)
        until(lambda: stage(office(client)), lambda one: one == "wartet")
        assert client.post(SKIP).status_code == 204
        until(lambda: stage(office(client)), lambda one: one == "ausgefallen")
        assert client.post(SKIP).status_code == 204  # Noch einmal ändert nichts.
        assert client.post(SKIP.replace("mondhafen", "werft")).status_code == 404


@pytest.mark.parametrize(
    ("error", "status"), [(NoFolderError, 409), (NoStartsError, 404), (PermissionError, 503)]
)
def test_what_does_not_work_says_why(
    rounds: Rounds, monkeypatch: pytest.MonkeyPatch, error: type[Exception], status: int
) -> None:
    def fails(*_: object) -> None:
        raise error

    with Pc(rounds).opened() as client:
        assert client.post("/api/bueros/werft/weitermachen").status_code == 404
        monkeypatch.setattr(DayEnding, "carry_on", fails)
        answer = client.post(CARRY_ON)
        assert (answer.status_code, bool(answer.json()["detail"])) == (status, True)
        monkeypatch.setattr(DayEnding, "of", fails)
        if status == 503:
            answer = client.get("/api/bueros/mondhafen/tagesabschluss")
            assert (answer.status_code, bool(answer.json()["detail"])) == (503, True)
