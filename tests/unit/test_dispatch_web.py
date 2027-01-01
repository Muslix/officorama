"""„Nächste Aufgabe von selbst“ über echtes HTTP: mit echter Einstellungsdatei, echtem Board und
dem eigenen Takt des Büros, und in der Vorführung."""

import os
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.history import What
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.dispatching import Dispatching
from officorama.buero.domain.readings import Condition, People
from officorama.buero.ports.sources import Sources
from officorama.shared.language import sentence
from officorama.shared.office import office_id
from officorama.steuerung.application.steering import Steering
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.proposing import proposing
from tests.unit.test_app import Office, running

QUICK = Pace(publish=0.01, dispatch=0.01)


class Harbour:
    def __init__(self, folder: Path) -> None:
        self.own = folder / "eigenes"
        self.project = folder / "Hafen"
        self.project.mkdir()
        (self.project / "project.godot").touch()  # Also gibt es hier „Spiel“ und „Grafik“.
        self.id = office_id(str(self.project))
        self.world = FakeWorld()
        self.post = FakeMailboxes()
        self.post.reports("k-a")
        self.world.people.answer = (
            person(
                "a",
                self.id,
                name="Kran",
                role="Spiel",
                condition=Condition.FREE,
                since=NOON - timedelta(hours=1),
                mailbox="k-a",
            ),
        )
        self.board = Board(BoardFile(self.own), lambda: NOON)
        self.office: Office

    def sources(self, sources: Sources) -> Sources:
        """Was ein anderer Test noch dazunimmt."""
        return sources

    @contextmanager
    def open(self) -> Generator[None]:
        settings, folders = Settings(self.own), Folders()
        proposed = proposing()
        attachments = OfficeFolders(settings, folders, proposed, lambda: (), None)
        attachments.open(str(self.project))
        offices = AttachedOffices(settings, folders, proposed)
        boards = OfficeBoards(Counting(BoardFile(self.own)), lambda: NOON)
        offices.interval = boards.interval = 60  # Von selbst sieht hier niemand nach.
        steering = Steering(self.post, FakeEnclosures(), lambda: NOON, lambda: "geheim")
        sources = replace(
            self.world.sources(),
            offices=offices,
            attachments=attachments,
            boards=boards,
            board=self.board,
            delivering=Delivering(BoardFile(self.own), lambda: NOON),
            controls=steering,
        )
        with running(Building(self.sources(sources), lambda: NOON, QUICK)) as (client, _, _):
            self.office = Office(client, self.post)
            yield

    def add(self, title: str = "Kran") -> int:
        draft = Draft(Texts(title), Column.NEXT, meant_for=Meant("Spiel"))
        return self.board.create(self.id, draft, USER)

    def says(self, path: str = "", office: str | None = None, **body: Any) -> tuple[int, Any]:
        return self.office.says(f"bueros/{office or self.id}/zustellen{path}", **body)

    def evening(self, path: str = "", **body: object) -> tuple[int, Any]:
        return self.office.says(f"bueros/{self.id}/feierabend{path}", **body)

    def goes_home(self) -> tuple[int, Any]:
        words = {"text": "Mach fertig.", "text_leitung": "Führ zusammen."}
        return self.evening(personen=["a"], minuten=30, nach_hause=False, **words)

    def gives(self, who: str = "a") -> tuple[int, Any]:
        return self.office.says(f"personen/{who}/naechste-karte")

    def until(self, there: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
        end = time.monotonic() + 8
        while not there(shown := self.office.client.get("/api/stand").json()["bueros"][0]):
            assert time.monotonic() < end, shown["zustellen"]
            time.sleep(0.01)
        return shown

    @property
    def people(self) -> People:
        answer = self.world.people.answer
        assert not isinstance(answer, Exception)
        return answer

    def source_ok(self, name: str) -> bool:
        sources = self.office.client.get("/api/stand").json()["quellen"]
        return next(each["ok"] for each in sources if each["name"] == name)

    def shows(self, **wanted: object) -> dict[str, Any]:
        return self.until(lambda shown: wanted.items() <= (shown["zustellen"] or {}).items())


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


def test_switched_on_the_card_goes_out_by_itself_also_after_a_restart(harbour: Harbour) -> None:
    number = harbour.add()
    with harbour.open():
        shown = harbour.shows(an=False, zugleich=4, woche=90, halt="aus")
        [someone] = shown["personen"]
        assert someone["naechste_karte"] == {
            "nummer": number,
            "titel": "Kran",
            "pruefen": False,
            "von_selbst": True,
            "haelt_auf": None,
            "belegt": [],
        }
        assert harbour.says(zugleich=2, woche=80) == (204, None)
        harbour.shows(an=False, zugleich=2, woche=80, halt="aus")
        assert harbour.post.boxes["k-a"].letters == ()
        assert harbour.says(an=True) == (204, None)
        shown = harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is not None)
        [someone] = shown["personen"]
        assert (someone["zugestellt"]["nummer"], someone["naechste_karte"]) == (number, None)
    with harbour.open():
        harbour.shows(an=True, zugleich=2, woche=80, halt=None)
        time.sleep(0.1)
    assert len(harbour.post.boxes["k-a"].letters) == 1


def test_after_hours_it_rests_also_after_a_restart(harbour: Harbour) -> None:
    with harbour.open():
        harbour.says(an=True)
        assert harbour.goes_home() == (204, None)
    number = harbour.add()
    with harbour.open():
        harbour.shows(halt="feierabend")
        time.sleep(0.1)
        [letter] = harbour.post.boxes["k-a"].letters
        assert letter.text == "Mach fertig."
        assert harbour.says("/weiter") == (204, None)
        harbour.shows(halt=None)
        assert harbour.evening("/ende") == (204, None)
        harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is not None)
    assert harbour.board.card(harbour.id, number).entries[-1].what is What.DELIVERED


def test_the_evening_takes_back_what_nobody_read_and_going_on_gives_it_again(
    harbour: Harbour,
) -> None:
    number = harbour.add()

    def last() -> What:
        return harbour.board.card(harbour.id, number).entries[-1].what

    with harbour.open():
        harbour.says(an=True)
        harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is not None)
        assert harbour.goes_home() == (204, None)
        assert last() is What.WITHDRAWN
        assert [each.text for each in harbour.post.boxes["k-a"].letters] == ["Mach fertig."]
        harbour.shows(halt="feierabend")
        # Das Büro sieht gleich nach und zeigt sie nicht weiter als zugestellt.
        harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is None)
        # Ein zweiter Klick auf „Feierabend“ hält nicht an, was der Nutzer wieder angestellt hat.
        harbour.says("/weiter")
        assert harbour.goes_home() == (204, None)
        harbour.shows(halt=None)
        harbour.says("/weiter")
        assert harbour.evening("/ende") == (204, None)
        harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is not None)
        assert last() is What.DELIVERED


def test_whether_a_role_checks_along_is_chosen_in_the_team_and_stays(harbour: Harbour) -> None:
    def along(role: str, on: bool) -> tuple[int, Any]:
        return harbour.office.says(f"bueros/{harbour.id}/mitpruefen", rolle=role, an=on)

    def chosen(shown: dict[str, Any]) -> dict[str, str | None]:
        return {row["name"]: row["prueft_mit"] for row in shown["rollen"]}

    harbour.add()
    with harbour.open():
        before = chosen(harbour.shows(an=False))
        assert (before["Grafik"], before["Test"], before["Prüfer"]) == ("ja", None, "nie")
        assert along("Grafik", False) == (204, None)
        harbour.until(lambda shown: chosen(shown)["Grafik"] == "nein")
        said, why = along("Prüfer", True)
        assert (said, "misst zum Rückblick" in why["detail"]) == (409, True)
        assert along("", True)[0] == 422
    with harbour.open():
        harbour.until(lambda shown: chosen(shown)["Grafik"] == "nein")
        assert along("Grafik", True) == (204, None)
        harbour.until(lambda shown: chosen(shown)["Grafik"] == "ja")


def test_the_button_gives_it_or_says_why_not(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = harbour.add()
    with harbour.open():
        assert harbour.gives("niemand") == (404, {"detail": "Diese Person ist nicht mehr da."})
        with monkeypatch.context() as patched:

            def broken(*_: object) -> None:
                raise BoardError(sentence("source.silent"))

            patched.setattr(Delivering, "deliver", broken)
            status, answer = harbour.gives()
            assert status == 503
            assert answer["detail"].startswith("Die Karte ging nicht hinaus: ")
        assert harbour.gives() == (200, {"nummer": number})
        harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is not None)
        status, answer = harbour.gives()
        assert (status, answer["detail"].split()[0]) == (409, "Sie")


def test_without_a_card_there_is_nothing_to_give(harbour: Harbour) -> None:
    harbour.board.assign(harbour.id, harbour.add(), Meant("Grafik"), USER)
    with harbour.open():
        status, answer = harbour.gives()
        assert (status, answer["detail"].split()[0]) == (409, "Am")


def test_an_orphan_holds_the_role_up_until_the_button_gives_it_away(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    stuck, waiting = harbour.add("Greifer"), harbour.add()
    harbour.board.take(harbour.id, stuck, Actor("alt", "Gestern", "Spiel"))
    path = f"karten/{stuck}/weitergeben"
    with harbour.open():
        harbour.says(an=True)
        shown = harbour.shows(
            verwaist=[{"nummer": stuck, "hatte": "Gestern", "an": [{"id": "a", "name": "Kran"}]}]
        )
        card = shown["personen"][0]["naechste_karte"]
        assert (card["nummer"], card["von_selbst"], card["haelt_auf"]) == (waiting, False, stuck)
        give = harbour.office.says
        assert give(f"bueros/fremd/{path}", an="a")[0] == 404
        assert give(f"bueros/{harbour.id}/{path}", an="niemand")[0] == 409
        with monkeypatch.context() as patched:

            def broken(*_: object) -> None:
                raise BoardError(sentence("source.silent"))

            patched.setattr(Board, "pass_on", broken)
            assert give(f"bueros/{harbour.id}/{path}", an="a")[0] == 503
        assert harbour.board.card(harbour.id, stuck).card.holder == Actor("alt", "Gestern", "Spiel")
        assert harbour.post.boxes["k-a"].letters == ()
        assert give(f"bueros/{harbour.id}/{path}", an="a") == (204, None)
        harbour.shows(verwaist=[])
    assert harbour.board.card(harbour.id, stuck).card.holder == Actor("a", "Kran", "Spiel")


def test_what_does_not_fit_or_cannot_be_saved_changes_nothing(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    harbour.add()
    with harbour.open():
        assert harbour.says(office="fremd", an=True)[0] == 404
        for wrong in ({"zugleich": 0}, {"zugleich": 21}, {"woche": 0}, {"woche": 101}):
            assert harbour.says("", None, **wrong)[0] == 422

        def full(*_: object) -> None:
            raise OSError("voll")

        monkeypatch.setattr(os, "replace", full)
        status, answer = harbour.says(an=True)
        assert (status, answer["detail"][:3]) == (503, "Das")
        time.sleep(0.05)
        assert harbour.post.boxes["k-a"].letters == ()


def test_a_withdrawn_letter_brings_the_card_back(harbour: Harbour) -> None:
    number = harbour.add()
    with harbour.open():
        harbour.gives()
        [letter] = harbour.post.boxes["k-a"].letters
        path = f"personen/a/nachrichten/{letter.id}/zurueckziehen"
        harbour.world.people.answer = tuple(
            replace(each, letters=(letter,)) for each in harbour.people
        )
        assert harbour.office.says(path) == (204, None)
    assert harbour.board.card(harbour.id, number).entries[-1].what is What.WITHDRAWN


def test_old_readings_deliver_nothing(harbour: Harbour) -> None:
    """Wer nach der letzten Lesung frei war, arbeitet vielleicht längst."""
    harbour.add()
    with harbour.open():
        people = harbour.people
        harbour.world.people.answer = PermissionError()
        harbour.until(lambda _: not harbour.source_ok("Personen"))
        harbour.says(an=True)
        time.sleep(0.1)
        assert harbour.post.boxes["k-a"].letters == ()
        harbour.world.people.answer = people
        harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is not None)


def test_a_failure_is_noted_once_and_it_goes_on(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[int] = []
    tend = Dispatching.tend

    def sometimes(dispatching: Dispatching) -> bool:
        calls.append(1)
        if len(calls) < 4:
            raise ValueError
        return tend(dispatching)

    monkeypatch.setattr(Dispatching, "tend", sometimes)
    harbour.add()
    with harbour.open():
        harbour.says(an=True)
        harbour.until(lambda shown: shown["personen"][0]["zugestellt"] is not None)
    assert [record.message for record in caplog.records].count("Das Zustellen setzt aus") == 1


def test_in_the_demo_two_cards_follow_each_other() -> None:
    now = 0.0
    sources, _ = demo(clock=lambda: now)
    now = 104
    assert sources.delivering
    assert sources.board
    office, boards = "mondhafen", sources.boards
    crew = [
        Actor(each.id, each.name, each.role)
        for each in sources.people.read().value
        if each.role and each.mailbox
    ]
    game = next(actor for actor in crew if actor.role == "Coder")
    boards.read()
    assert sources.delivering.deliver(office, 20, game, crew)
    for _ in range(2):  # Er liest noch.
        now += 0.5
        assert len(boards.read().value[office].dispatch.out) == 1
    now += 0.5
    boards.read()
    assert sources.board.look(office).contents.cards[20].column is Column.DONE
    # Karte 19 wartet auf eine Antwort des Nutzers.
    assert not sources.delivering.deliver(office, 19, game, crew)
    sources.board.answer(office, 11, "Nein, er schließt", 1, USER)
    assert not sources.delivering.deliver(office, 19, game, crew)
    sources.board.answer(office, 11, "Ja, alles läuft weiter", 2, USER)
    assert sources.delivering.deliver(office, 19, game, crew)
    now += 1.5
    boards.read()
    assert sources.board.look(office).contents.cards[19].holder == game
