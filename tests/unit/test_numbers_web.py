"""Die Ansicht „Zahlen“ über echtes HTTP, so wie die Seite sie benutzt."""

from collections.abc import Generator
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.domain.card import Column
from officorama.board.domain.measuring import Figures
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building, Pace
from officorama.team.domain.team import Check, Former, Team
from tests.unit.boards import NOON
from tests.unit.offices import FakeWorld
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_wire import differences, example
from tests.unit.workshop import OFFICE, Workshop, at

ROUTE = "/api/bueros/<id>/ablauf"
OWN = {
    "was": "Immer derselbe Spielstand.",
    "gezaehlt": "Versuche",
    "je": "Probe",
    "genug": 2,
    "vorher": [{"text": "Montag", "wert": 4}, {"text": "Dienstag", "wert": 6}],
}


@pytest.fixture
def shop(tmp_path: Path) -> Workshop:
    return Workshop(tmp_path)


@pytest.fixture
def site(shop: Workshop) -> Generator[Site]:
    world = FakeWorld()
    checks = (
        Check(1, "Erst fragen.", "doppelte Suchen", "3", "0", "wirkt"),
        Check(2, "Kurze Übergaben.", "Tokens", "9000", "", ""),
    )
    world.teams.answer = {OFFICE: Team(former=Former(checks=checks))}
    sources = replace(
        world.sources(),
        boards=OfficeBoards(Counting(shop.store), lambda: NOON),
        board=Board(shop.store, lambda: shop.now),
    )
    with running(Building(sources, lambda: NOON, Pace(publish=0.01))) as (client, _, _):
        yield Site(client)


def test_an_office_without_a_card_has_no_numbers_yet(site: Site) -> None:
    assert site.get("ablauf") == {"karten": [], "aenderungen": [], "in_datei": 2}


def test_it_looks_like_the_example_in_the_spec(shop: Workshop, site: Site) -> None:
    number = shop.finish(0, 30, reopened=1)
    shop.numbers.record(OFFICE, number, Figures(at(30), 60, 3, 90_000, 40_000))
    shop.now = at(100)
    for body in (OWN | {"hinweis": "Anderes Modell."}, {"was": "Prüft.", "mass": "dauer"}):
        assert site.post("ablauf", body).status_code == 201
    site.post("ablauf/uebernehmen")
    site.post("ablauf/1/faelle/1/zaehlt", {"grund": "Verzählt."})
    found = site.get("ablauf")
    assert list(differences(example(ROUTE), found, "ablauf")) == []
    [card] = found["karten"]
    assert (card["nummer"], card["werte"]["wieder_offen"]) == (number, 1)
    assert card["werte"]["gelesen"] == 40_000
    assert [each["nummer"] for each in found["aenderungen"]] == [4, 3, 2, 1]


def test_from_the_change_to_the_verdict(shop: Workshop, site: Site) -> None:
    shop.create(0)
    [reform] = site.post("ablauf", OWN).json()["aenderungen"]
    assert (reform["urteil"], reform["vorher"]["schnitt"], reform["nachher"]["schnitt"]) == (
        "nicht_messbar",
        5,
        None,
    )
    for text, value in (("Mittwoch", 2), ("Donnerstag", 1.5), ("Sturm", 40)):
        answer = site.post("ablauf/1/faelle", {"text": text, "wert": value})
    [reform] = answer.json()["aenderungen"]
    assert reform["urteil"] == "nicht_geholfen"
    answer = site.post("ablauf/1/faelle/5/zaehlt", {"grund": "Godot stürzte ab."})
    [reform] = answer.json()["aenderungen"]
    assert (reform["urteil"], reform["nachher"]) == (
        "geholfen",
        {"faelle": 2, "schnitt": 1.75, "alle": {"faelle": 3, "schnitt": 14.5}},
    )
    assert reform["faelle"][-1]["zaehlt_nicht"]["wer"]["id"] == "du"
    [reform] = site.post("ablauf/1/faelle/5/zaehlt", {}).json()["aenderungen"]
    assert (reform["urteil"], reform["faelle"][-1]["zaehlt_nicht"]) == ("nicht_geholfen", None)
    [reform] = site.post("ablauf/1/hinweise", {"text": "Neue Rolle."}).json()["aenderungen"]
    assert [note["text"] for note in reform["notizen"]] == ["Neue Rolle."]
    assert site.get("ablauf")["aenderungen"] == [reform]


def test_the_file_is_taken_over_once(shop: Workshop, site: Site) -> None:
    shop.create(0)
    assert site.get("ablauf")["in_datei"] == 2
    for _ in range(2):
        found = site.post("ablauf/uebernehmen").json()
        assert found["in_datei"] == 0
        assert [each["datei"]["urteil"] for each in found["aenderungen"]] == ["", "wirkt"]


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("ablauf", OWN | {"vorher": []}, 422),
        ("ablauf", OWN | {"was": ""}, 422),
        ("ablauf", OWN | {"genug": 1}, 422),
        ("ablauf", OWN | {"seit": "2030-01-01T00:00:00+01:00"}, 422),
        ("ablauf", OWN | {"seit": "2026-12-01T00:00:00"}, 422),
        ("ablauf", {"was": "Neu.", "mass": "dauer"}, 422),
        ("ablauf/1/faelle", {"text": "Montag", "wert": -1}, 422),
        ("ablauf/1/faelle/9/zaehlt", {"grund": "Fremd."}, 404),
        ("ablauf/9/hinweise", {"text": "Neu."}, 404),
        ("ablauf/1/faelle", {"text": "Mittwoch", "wert": 1}, 409),
    ],
)
def test_what_does_not_go_is_said(
    shop: Workshop, site: Site, path: str, body: object, status: int
) -> None:
    shop.create(0)
    site.post("ablauf", OWN | {"was": "Schon da."})
    site.post("ablauf/1/faelle", {"text": "Mittwoch", "wert": 1})
    before = site.get("ablauf")
    assert site.post(path, body).status_code == status
    assert site.get("ablauf") == before


def test_an_unknown_office_is_not_there(site: Site) -> None:
    site.office = "fort"
    assert site.post("ablauf", OWN).status_code == 404


def test_a_measured_change_begins_when_the_user_says(shop: Workshop, site: Site) -> None:
    shop.finish(0, 30)
    shop.finish(60, 90)
    shop.now = at(100)
    body = {"was": "Prüft.", "mass": "wieder_offen", "seit": at(45).isoformat()}
    [reform] = site.post("ablauf", body).json()["aenderungen"]
    assert [case["seite"] for case in reform["faelle"]] == ["vorher", "nachher"]
    assert shop.board.look(OFFICE).contents.cards[1].column is Column.DONE
