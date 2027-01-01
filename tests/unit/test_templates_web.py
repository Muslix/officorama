"""Eigene Vorlagen über echtes HTTP: speichern, ändern, löschen und nach einem Neustart
wiederfinden; mit der echten Einstellungsdatei und mit der Vorführung."""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.own_files import SETTINGS
from officorama.buero.application.building import Building
from officorama.buero.domain.roles import guests_in
from officorama.shared.language import Language
from officorama.steuerung.domain.post import LONGEST_TEXT
from tests.unit.offices import NOON, FakeWorld
from tests.unit.post import FakeMailboxes
from tests.unit.test_app import Office, running
from tests.unit.test_squads_web import QUICK, Street, until

TASK = 'Prüf "alles":\n\n- Tür & Tor\n- 100 % 🚀'
NIGHT: dict[str, Any] = {
    "name": "Nachts prüfen",
    "rolle": "Ideen",
    "mit": {"modell": "sonnet", "aufwand": "medium"},
    "auftrag": TASK,
}


@pytest.fixture
def street(tmp_path: Path) -> Street:
    return Street(tmp_path)


def says(street: Street, path: str = "", office: str | None = None, **body: object) -> Any:
    where = f"bueros/{office or street.harbour}/vorlagen{path}"
    answer: tuple[int, Any] = street.office.says(where, **body)
    status, said = answer
    return status if status < 300 else (status, said["detail"])


def shows(street: Street, *templates: dict[str, Any], office: str | None = None) -> None:
    street.until(lambda shown: shown["vorlagen"] == list(templates), office)


def test_a_template_is_there_after_a_restart_and_only_in_its_office(street: Street) -> None:
    with street.open():
        shows(street)
        assert says(street, **NIGHT) == 204
        shows(street, NIGHT)
        shows(street, office=street.tower)
    with street.open():
        shows(street, NIGHT)
        changed = NIGHT | {"name": "Bei Nacht prüfen", "auftrag": "Nur den Kran."}
        assert says(street, **changed, bisher="Nachts prüfen") == 204
        shows(street, changed)
        # Wer zweimal klickt, löscht einmal.
        for _ in range(2):
            assert says(street, "/loeschen", name="Bei Nacht prüfen") == 204
        shows(street)
    with street.open():
        shows(street)
    [entry, _] = json.loads((street.own / SETTINGS).read_text(encoding="utf-8"))["bueros"]
    assert "vorlagen" not in entry


def test_each_refusal_says_why_and_saves_nothing(street: Street) -> None:
    with street.open():
        assert says(street, **NIGHT) == 204
        for change, status, why in (
            ({}, 409, "Nachts prüfen"),  # Ein zweiter Klick legt keine zweite an.
            ({"name": " "}, 409, "Name"),
            ({"rolle": "Ton & del"}, 409, "Rolle"),
            ({"auftrag": " "}, 409, "Auftrag"),
            ({"auftrag": "x" * (LONGEST_TEXT + 1)}, 409, "Auftrag"),
            ({"bisher": "Weg"}, 409, "Weg"),
            ({"mit": {"modell": "opus & del", "aufwand": "low"}}, 422, "Modell"),
            ({"mit": {"modell": "opus", "aufwand": "ultra"}}, 422, "Stufe"),
        ):
            given, text = says(street, **NIGHT | change)
            assert (given, why in text, text[-1]) == (status, True, "."), text
        assert says(street, office="gibtsnicht", **NIGHT)[0] == 404
        assert says(street, "/loeschen", office="gibtsnicht", name="x")[0] == 404
        shows(street, NIGHT)


def test_a_full_disk_is_said(street: Street, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_: object) -> None:
        raise OSError("voll")

    with street.open():
        monkeypatch.setattr(os, "replace", full)
        status, text = says(street, **NIGHT)
        assert (status, text[-1]) == (503, ".")
        shows(street)


def test_what_the_file_says_wrongly_is_missing_and_the_rest_stays(street: Street) -> None:
    with street.open():
        assert says(street, **NIGHT) == 204
    path = street.own / SETTINGS
    settings = json.loads(path.read_text(encoding="utf-8"))
    [entry, other] = settings["bueros"]
    wrong = [5, {"name": "Halb"}, NIGHT | {"mit": {"modell": "ufo", "aufwand": "low"}}]
    entry["vorlagen"] = [*wrong, NIGHT, NIGHT | {"name": " "}]
    other["vorlagen"] = "keine Liste"
    path.write_text(json.dumps(settings), encoding="utf-8")
    with street.open():
        shows(street, NIGHT)
        shows(street, office=street.tower)


def test_a_role_of_a_template_starts_in_every_office(street: Street) -> None:
    with street.open():
        for role in guests_in(Language.GERMAN):
            body = {"rolle": role, "auftrag": f" {TASK}\n"}
            assert street.office.says(f"bueros/{street.harbour}/sitzungen", **body)[0] == 204
    assert [role for _, role in street.starts.places] == list(guests_in(Language.GERMAN))
    assert street.starts.assignments == [TASK] * 3


def test_the_demo_has_a_template_and_keeps_new_ones_until_it_ends() -> None:
    sources, clock = demo()
    with running(Building(sources, clock, QUICK)) as (client, _, _):
        office = Office(client, FakeMailboxes())

        def harbour() -> dict[str, Any]:
            return client.get("/api/stand").json()["bueros"][0]

        def shows_names(*names: str) -> None:
            """Der Stand kommt nach dem Speichern einen Augenblick später."""
            until(harbour, lambda shown: [each["name"] for each in shown["vorlagen"]] == [*names])

        shows_names("Hafen bei Nacht prüfen")
        assert office.says("bueros/mondhafen/vorlagen", **NIGHT)[0] == 204
        shows_names("Hafen bei Nacht prüfen", "Nachts prüfen")


def test_without_a_place_to_save_there_is_nothing_to_save() -> None:
    assert Building(FakeWorld().sources(), lambda: NOON).templating is None
