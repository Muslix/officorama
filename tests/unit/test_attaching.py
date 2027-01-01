"""Büros eröffnen, umbenennen und schließen, über echtes HTTP."""

import contextlib
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import httpx2
import pytest

from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.application.building import Building
from officorama.buero.ports.attachments import FolderDialog
from officorama.shared.office import office_id
from officorama.sitzungen.domain.places import Place
from tests.unit.offices import NOON, FakeWorld
from tests.unit.post import FakeMailboxes
from tests.unit.proposing import proposing
from tests.unit.test_app import HEADERS, Office, running


class FakeDialog(FolderDialog):
    """Steht da, bis `answer` gesetzt ist, so wie der echte auf den Nutzer wartet."""

    def __init__(self) -> None:
        self.answer: str | OSError | None = None
        self.ready = threading.Event()
        self.open = threading.Event()

    def choose(self) -> str | None:
        self.open.set()
        self.ready.wait(10)
        if isinstance(self.answer, OSError):
            raise self.answer
        return self.answer


@contextmanager
def attaching(
    folder: Path, *places: Place, dialog: FolderDialog | None = None
) -> Generator[tuple[Office, threading.Thread]]:
    """Ein Programm mit echten Einstellungen. Die Quellen lesen fast nie von selbst."""
    settings, folders, world = Settings(folder / "eigenes"), Folders(), FakeWorld()
    proposed = proposing()
    offices = AttachedOffices(settings, folders, proposed)
    offices.interval = 60
    world.people.answer = ()
    attachments = OfficeFolders(settings, folders, proposed, lambda: places, dialog)
    sources = replace(world.sources(), offices=offices, attachments=attachments)
    with running(Building(sources, lambda: NOON)) as (client, _, thread):
        yield Office(client, FakeMailboxes()), thread


def names(office: Office) -> list[str]:
    return [entry["name"] for entry in office.client.get("/api/stand").json()["bueros"]]


def until_named(office: Office, *expected: str) -> None:
    end = time.monotonic() + 5
    while names(office) != list(expected):
        assert time.monotonic() < end, names(office)
        time.sleep(0.005)


def test_an_office_is_opened_renamed_and_closed_and_shows_at_once(tmp_path: Path) -> None:
    folder = tmp_path / "Häfen" / "Mein Hafen"
    folder.mkdir(parents=True)
    with attaching(tmp_path) as (office, _):
        assert names(office) == []
        status, answer = office.says("bueros", ordner=f'"{folder}"')
        assert (status, answer) == (200, {"id": office_id(str(folder))})
        until_named(office, "Mein Hafen")
        path = f"bueros/{office_id(str(folder))}"
        assert office.says(f"{path}/name", name="  Hafen Süd ") == (204, None)
        until_named(office, "Hafen Süd")
    with attaching(tmp_path) as (office, _):  # nach dem Neustart
        assert names(office) == ["Hafen Süd"]
        assert office.says(f"{path}/name", name="") == (204, None)
        until_named(office, "Mein Hafen")
        assert office.says(f"{path}/schliessen") == (204, None)
        until_named(office)
        gone = (404, {"detail": "Dieses Büro gibt es nicht."})
        assert office.says(f"{path}/schliessen") == gone
        assert office.says(f"{path}/name", name="Zu spät") == gone


def test_the_model_of_a_role_is_kept_and_shows_at_once(tmp_path: Path) -> None:
    opus, sonnet = (
        {"modell": "opus", "aufwand": "xhigh"},
        {"modell": "sonnet", "aufwand": "medium"},
    )

    def shown(office: Office) -> object:
        [entry] = office.client.get("/api/stand").json()["bueros"]
        return entry["modelle"]

    def until(office: Office, everyone: object, *roles: object) -> None:
        wanted = {"alle": everyone, "rollen": list(roles), "zuletzt": []}
        end = time.monotonic() + 5
        while shown(office) != wanted:
            assert time.monotonic() < end, shown(office)
            time.sleep(0.005)

    path = f"bueros/{office_id(str(tmp_path))}/modell"
    with attaching(tmp_path) as (office, _):
        gone = (404, {"detail": "Dieses Büro gibt es nicht."})
        assert office.says(path, rolle="Spiel", **sonnet) == gone
        office.says("bueros", ordner=str(tmp_path))
        until_named(office, tmp_path.name)
        until(office, opus)
        assert office.says(path, rolle=" Spiel ", **sonnet) == (204, None)
        until(office, opus, {"rolle": "Spiel", **sonnet})
    with attaching(tmp_path) as (office, _):  # nach dem Neustart
        until(office, opus, {"rolle": "Spiel", **sonnet})
        status, answer = office.says(path, rolle="Spiel", modell="gpt", aufwand="low")
        assert (status, "claude-sonnet-5-6" in str(answer)) == (422, True)
        assert office.says(path, rolle="Spiel", modell="opus", aufwand="ultra")[0] == 422
        assert office.says(path, rolle="", **sonnet)[0] == 422
        assert office.says("sprache", sprache="en") == (200, {"aenderung": None})
        no_model = office.says(path, rolle="Spiel", modell="gpt", aufwand="low")
        assert "does not know this model" in str(no_model)
        no_effort = office.says(path, rolle="Spiel", modell="opus", aufwand="ultra")
        assert "level of effort" in str(no_effort)
        assert office.says(path, rolle=None, **sonnet) == (204, None)
        until(office, sonnet)


def test_a_role_of_its_own_gets_its_desk_and_keeps_it(tmp_path: Path) -> None:
    path = f"bueros/{office_id(str(tmp_path))}/ausstattung"

    def saved() -> object:
        return Settings(tmp_path / "eigenes").offices()[0].outfits

    with attaching(tmp_path) as (office, _):
        gone = (404, {"detail": "Dieses Büro gibt es nicht."})
        assert office.says(path, rolle="Regatten", ausstattung="texte") == gone
        office.says("bueros", ordner=str(tmp_path))
        assert office.says(path, rolle=" Regatten ", ausstattung="texte") == (204, None)
        assert office.says(path, rolle="Regatten", ausstattung="texte") == (204, None)
        assert saved() == {"Regatten": "texte"}
        assert office.says(path, rolle="Regatten", ausstattung="segel")[0] == 422
        assert office.says(path, rolle=None, ausstattung="texte")[0] == 422
        assert office.says(path, rolle="Regatten", ausstattung=None) == (204, None)
        assert saved() == {}


def test_every_refusal_is_a_whole_sentence(tmp_path: Path) -> None:
    missing = tmp_path / "Weg"
    with attaching(tmp_path) as (office, _):
        assert office.says("bueros", ordner=str(missing)) == (
            422, {"detail": f"Den Ordner {missing} gibt es nicht, "
                            "oder sein Laufwerk ist gerade nicht da."},
        )  # fmt: skip
        assert office.says("bueros", ordner=" ")[0] == 422
        assert office.says("bueros/x/name", name="x" * 81)[0] == 422
        settings = tmp_path / "eigenes" / "einstellungen.json"
        settings.parent.mkdir()
        settings.write_text("{", encoding="utf-8")
        assert office.says("bueros", ordner=str(tmp_path)) == (
            503, {"detail": "einstellungen.json ist nicht verständlich. "
                            "Darum ändert das Büro nichts daran."},
        )  # fmt: skip


def test_nobody_else_opens_or_closes_an_office(tmp_path: Path) -> None:
    dialog = FakeDialog()
    with attaching(tmp_path, dialog=dialog) as (office, _):
        for path in ("bueros", "ordner/waehlen", "bueros/x/name", "bueros/x/schliessen"):
            answer = office.client.post(f"/api/{path}", json={}, headers=HEADERS)
            assert answer.status_code == 403
        assert not dialog.open.is_set()


def test_folders_are_offered_with_their_time(tmp_path: Path) -> None:
    with attaching(tmp_path, Place(str(tmp_path), NOON)) as (office, _):
        answer = office.client.get("/api/ordner").json()
        [offered] = answer["zuletzt"]
        assert (answer["dialog"], offered["ordner"]) == (False, str(tmp_path))
        assert offered["name"] == tmp_path.name
        assert offered["zeit"] == NOON.astimezone().isoformat(timespec="seconds")
        assert office.says("ordner/waehlen")[0] == 404


def test_the_dialog_answers_with_the_folder_or_nothing(tmp_path: Path) -> None:
    dialog = FakeDialog()
    dialog.ready.set()
    with attaching(tmp_path, dialog=dialog) as (office, _):
        assert office.client.get("/api/ordner").json()["dialog"] is True
        for answer in ("E:\\Häfen", None):
            dialog.answer = answer
            assert office.says("ordner/waehlen") == (200, {"ordner": answer})
        dialog.answer = OSError()
        status, answer = office.says("ordner/waehlen")
        assert (status, "ging nicht auf" in str(answer)) == (503, True)


def test_only_one_dialog_at_a_time(tmp_path: Path) -> None:
    dialog = FakeDialog()
    with attaching(tmp_path, dialog=dialog) as (office, _):
        answers: list[object] = []
        first = threading.Thread(target=lambda: answers.append(office.says("ordner/waehlen")))
        first.start()
        assert dialog.open.wait(5)
        assert office.says("ordner/waehlen") == (
            409, {"detail": "Der Ordnerdialog ist schon offen."},
        )  # fmt: skip
        dialog.ready.set()
        first.join(5)
        assert answers == [(200, {"ordner": None})]


def test_a_forgotten_dialog_does_not_hold_up_the_end(tmp_path: Path) -> None:
    dialog = FakeDialog()

    def choose(office: Office) -> None:
        # Das Programm endet mitten in der Antwort.
        with contextlib.suppress(httpx2.HTTPError, ValueError):
            office.says("ordner/waehlen")

    with attaching(tmp_path, dialog=dialog) as (office, thread):
        page = threading.Thread(target=choose, args=(office,))
        page.start()
        assert dialog.open.wait(5)
        assert office.says("beenden") == (204, None)
        thread.join(5)
        assert not thread.is_alive()
        dialog.ready.set()
        page.join(5)


@pytest.mark.parametrize("folder", ["", "Spiel", "D:Spiel"])
def test_the_demo_refuses_half_a_path(folder: str) -> None:
    with running(Building(*demo(standing_at=62))) as (client, _, _):
        office = Office(client, FakeMailboxes())
        assert office.says("bueros", ordner=folder)[0] == 422


def test_the_demo_opens_renames_and_closes_until_it_ends() -> None:
    with running(Building(*demo(standing_at=62))) as (client, _, _):
        office = Office(client, FakeMailboxes())
        mondhafen, verein = names(office)
        chosen = office.says("ordner/waehlen")[1]
        assert chosen == {"ordner": client.get("/api/ordner").json()["zuletzt"][0]["ordner"]}
        status, _ = office.says("bueros", ordner="E:\\Häfen\\Neu hier")
        assert status == 200
        until_named(office, mondhafen, verein, "Neu hier")
        [first, _, new] = client.get("/api/stand").json()["bueros"]
        assert new["wandfarbe"] not in {first["wandfarbe"], "schiefer"}
        assert office.says(f"bueros/{first['id']}/schliessen") == (204, None)
        assert office.says(f"bueros/{new['id']}/name", name="Hafen") == (204, None)
        until_named(office, verein, "Hafen")
        # Wer es wieder öffnet, trifft dieselben Menschen.
        assert office.says("bueros", ordner=first["ordner"]) == (200, {"id": first["id"]})
        until_named(office, verein, "Hafen", mondhafen)
        again = client.get("/api/stand").json()["bueros"][2]
        assert len(again["personen"]) == len(first["personen"]) > 0
