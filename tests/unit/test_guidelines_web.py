"""Die Arbeitsregeln über echtes HTTP, so wie die Ansicht „Team“ sie benutzt."""

import json
import time
from collections.abc import Generator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER
from officorama.board.domain.roster import BoardRole
from officorama.board.domain.rule import Decision
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.readings import Office
from tests.unit.boards import ART, LEAD, NOON
from tests.unit.offices import FakeWorld
from tests.unit.post import FakeMailboxes
from tests.unit.test_app import Office as Page
from tests.unit.test_app import running
from tests.unit.test_board_meeting import Round
from tests.unit.test_board_web import Site, opened
from tests.unit.test_dispatch_web import QUICK, Harbour
from tests.unit.test_wire import differences, example
from tests.unit.workshop import OFFICE

ROUTE = "/api/bueros/<id>/regeln"
BRANCH = "Jede Karte bekommt einen eigenen Branch."


@pytest.fixture
def shop(tmp_path: Path) -> Round:
    return Round(tmp_path)


@pytest.fixture
def site(shop: Round) -> Generator[Site]:
    sources = replace(
        FakeWorld().sources(),
        boards=OfficeBoards(Counting(shop.store), lambda: NOON),
        board=Board(shop.store, lambda: shop.now),
    )
    with running(Building(sources, lambda: NOON, Pace(publish=0.01))) as (client, _, _):
        yield Site(client)


def rows(found: Any, key: str = "regeln") -> list[tuple[str, str, list[str]]]:
    return [(each["id"], each["text"], each["fuer"]) for each in found[key]]


def test_the_user_brings_a_rule_all_the_way(site: Site) -> None:
    empty: dict[str, list[object]] = {
        "regeln": [],
        "vorschlaege": [],
        "frueher": [],
        "zu_viel_fuer": [],
    }
    assert site.get("regeln") == empty
    new = site.post("regeln", {"text": BRANCH})
    assert (new.status_code, rows(new.json())) == (201, [("r1", BRANCH, [])])
    site.post("regeln", {"text": "Erst fragen.", "fuer": ["Grafik"]})
    changed = site.post("regeln/1", {"text": "Anders.", "fuer": ["Spiel"], "fassung": 1})
    assert rows(changed.json())[0] == ("r1", "Anders.", ["Spiel"])
    ordered = site.post("regeln/ordnen", {"reihenfolge": ["r2", "r1"]})
    assert [each[0] for each in rows(ordered.json())] == ["r2", "r1"]
    ended = site.post("regeln/2/entscheidung", {"art": "beenden", "grund": "Überholt."})
    assert rows(ended.json(), "frueher") == [("r2", "Erst fragen.", ["Grafik"])]
    assert ended.json()["frueher"][0]["entschieden"]["grund"] == "Überholt."
    assert [each["schritt"] for each in site.get("regeln/1/verlauf")["verlauf"]] == [
        "angelegt",
        "geaendert",
    ]


def test_it_looks_like_the_example_in_the_spec(shop: Round, site: Site) -> None:
    guidelines = shop.board.guidelines
    guidelines.add(OFFICE, BRANCH, [], USER)
    guidelines.add(OFFICE, "Vorgeschlagen.", ["Spiel"], LEAD)
    guidelines.add(OFFICE, "Abgeschafft.", [], USER)
    shop.agree()
    shop.meetings.reach(OFFICE, 1, [ART])
    site.post("regeln/3/entscheidung", {"art": "beenden"})
    site.post("regeln/1", {"text": "Anders.", "fassung": 1})
    found = site.get("regeln")
    assert [each["id"] for each in found["regeln"]] == ["r1", "m1"]
    assert list(differences(example(ROUTE), found)) == []
    assert list(differences(example(f"{ROUTE}/<nr>/verlauf"), site.get("regeln/1/verlauf"))) == []


def test_the_copy_as_json_has_them_all_with_their_story(shop: Round, site: Site) -> None:
    guidelines = shop.board.guidelines
    guidelines.add(OFFICE, BRANCH, [], USER)
    guidelines.add(OFFICE, "Vorgeschlagen.", ["Spiel"], LEAD)
    guidelines.add(OFFICE, "Abgeschafft.", [], USER)
    guidelines.decide(OFFICE, 3, Decision.DROP, USER, reason="Überholt.")
    shop.agree()
    shop.board.roles.keep(OFFICE, (BoardRole("Spiel", "Baut.", ("Bau",)),))
    copy, seen = site.get("board/kopie?art=json"), site.get("regeln")
    assert copy["rollen"] == [{"name": "Spiel", "aufgabe": "Baut.", "frueher": ["Bau"]}]
    rules = copy["arbeitsregeln"]
    assert [{k: v for k, v in each.items() if k != "verlauf"} for each in rules] == [
        *seen["regeln"],
        *seen["vorschlaege"],
        *seen["frueher"],
    ]
    assert [(each["id"], [one["schritt"] for one in each["verlauf"]]) for each in rules] == [
        ("r1", ["angelegt"]),
        ("m1", []),
        ("r2", ["vorgeschlagen"]),
        ("r3", ["angelegt", "abgeschafft"]),
    ]
    assert rules[-1]["verlauf"] == site.get("regeln/3/verlauf")["verlauf"]


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("regeln", {"text": " "}, 422),
        ("regeln", {"text": BRANCH}, 409),
        ("regeln/1", {"text": "Neu.", "fassung": 7}, 409),
        ("regeln/9", {"text": "Neu.", "fassung": 1}, 404),
        ("regeln/1/entscheidung", {"art": "bestaetigen"}, 409),
    ],
)
def test_a_refusal_says_why(site: Site, path: str, body: object, status: int) -> None:
    site.post("regeln", {"text": BRANCH})
    refused = site.post(path, body)
    assert refused.status_code == status, refused.text
    assert refused.json()["detail"].endswith(".")


def test_it_says_for_whom_there_are_too_many(shop: Round, site: Site) -> None:
    shop.board.roles.keep(OFFICE, (BoardRole("Spiel"), BoardRole("Grafik")))
    for number in range(8):
        shop.board.guidelines.add(OFFICE, f"{number} {'x' * 990}", ["Grafik"], USER)
    assert site.get("regeln")["zu_viel_fuer"] == ["Grafik"]


# Im laufenden Büro


def test_who_is_at_work_hears_it_and_the_user_may_take_it_back(tmp_path: Path) -> None:
    harbour = Harbour(tmp_path)
    harbour.add()
    with harbour.open():
        says = harbour.office.says
        assert says(f"bueros/{harbour.id}/regeln", text=BRANCH)[0] == 201
        harbour.until(lambda _: bool(harbour.post.boxes["k-a"].letters))
        [letter] = harbour.post.boxes["k-a"].letters
        assert (letter.quiet, BRANCH in letter.text) == (True, True)
        assert says(f"personen/a/nachrichten/{letter.id}/zurueckziehen") == (204, None)
        harbour.until(lambda _: not harbour.post.boxes["k-a"].letters)
        time.sleep(0.05)
        assert not harbour.post.boxes["k-a"].letters


def test_a_suggestion_of_the_lead_waits_for_the_user(shop: Round, site: Site) -> None:
    shop.board.guidelines.add(OFFICE, BRANCH, ["Spiel"], LEAD)

    def waiting() -> list[Any]:
        return site.client.get("/api/stand").json()["fuer_dich"]

    end = time.monotonic() + 8
    while not (found := waiting()):
        assert time.monotonic() < end
        time.sleep(0.01)
    [notice] = found
    assert (notice["art"], notice["nummer"], notice["text"]) == ("arbeitsregel", 1, BRANCH)
    assert notice["regel"] == {
        "meeting": None,
        "was": BRANCH,
        "fuer": ["Spiel"],
        "gemessen": None,
        "entscheidet": "nutzer",
    }
    done = site.post("regeln/1/entscheidung", {"art": "bestaetigen", "fuer": []})
    assert rows(done.json()) == [("r1", BRANCH, [])]
    while waiting():
        assert time.monotonic() < end
        time.sleep(0.01)


def counted(site: Site, valid: int, waiting: int) -> None:
    """Wartet, bis der Stand so viele geltende und so viele vorgeschlagene nennt."""
    end, seen = time.monotonic() + 8, None
    while seen != (valid, waiting):
        assert time.monotonic() < end, seen
        board = site.tally()
        seen = board and (board["regeln"], board["regeln_offen"])


def test_the_state_counts_what_applies_and_what_waits(shop: Round, site: Site) -> None:
    """Nur Zahlen: Mehr braucht die Tafel im Raum nicht."""
    counted(site, 0, 0)
    for number in range(1, 27):
        shop.board.guidelines.add(OFFICE, f"Regel {number}", [], USER)
    counted(site, 26, 0)
    shop.board.guidelines.add(OFFICE, BRANCH, ["Spiel"], LEAD)
    shop.board.guidelines.add(OFFICE, "Erst fragen.", [], LEAD)
    counted(site, 26, 2)
    assert BRANCH not in json.dumps(site.tally())
    site.post("regeln/27/entscheidung", {"art": "bestaetigen"})
    site.post("regeln/28/entscheidung", {"art": "ablehnen", "grund": "Nein."})
    counted(site, 27, 0)
    site.post("regeln/1/entscheidung", {"art": "beenden"})
    counted(site, 26, 0)
    # Eine aus einem Meeting gilt wie die eigenen, und die Ansicht „Team“ zählt genauso.
    shop.agree()
    counted(site, 27, 0)
    assert len(site.get("regeln")["regeln"]) == 27


def test_each_office_counts_its_own(tmp_path: Path) -> None:
    world = FakeWorld()
    world.offices.answer = (
        Office(OFFICE, "Hafen", "D:\\Hafen"),
        Office("turm", "Turm", "D:\\Turm"),
    )
    world.checkouts.answer = {OFFICE: None, "turm": None}
    with opened(tmp_path, world) as harbour:
        tower = replace(harbour, office="turm")
        for number in range(3):
            harbour.post("regeln", {"text": f"Regel {number}"})
        tower.post("regeln", {"text": BRANCH})
        Board(BoardFile(tmp_path), lambda: NOON).guidelines.add("turm", "Erst fragen.", [], LEAD)
        counted(harbour, 3, 0)
        counted(tower, 1, 1)


def test_the_demo_has_some_too_and_somebody_who_starts_knows_them() -> None:
    with running(Building(*demo(standing_at=162), QUICK)) as (client, _, _):
        page = Page(client, FakeMailboxes())
        found = client.get("/api/bueros/mondhafen/regeln").json()
        assert (len(found["regeln"]), len(found["vorschlaege"])) == (3, 1)
        letters = [
            letter["text"]
            for office in client.get("/api/stand").json()["bueros"]
            for person in office["personen"]
            for letter in person["post"]
        ]
        assert not [text for text in letters if "Arbeitsregeln" in text]
        status, _ = page.says("bueros/mondhafen/regeln", text="Neu.")
        assert status == 201
