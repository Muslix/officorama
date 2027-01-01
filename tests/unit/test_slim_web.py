"""Die Ansicht „Schlanke Sitzungen“ über echtes HTTP, mit echten Einstellungen und einem echten
Kassenbuch über erfundene Protokolle."""

import json
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.counted_calls import CountedCalls
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.application.building import Building
from officorama.buero.domain.slimming import OfficeSlim
from officorama.buero.domain.spending import Former
from officorama.buero.ports.slimming import Slimmer
from officorama.shared.office import office_id
from officorama.steuerung.adapters.claude_shelf import ClaudeShelf
from officorama.steuerung.domain.slim import GROUPS, Extra, Kind
from officorama.verbrauch.adapters.ledger_file import LedgerFile
from officorama.verbrauch.domain.booking import LedgerError, Use
from officorama.verbrauch.ports.ledger import Mark, Page
from tests.unit.offices import NOON, FakeWorld
from tests.unit.post import FakeMailboxes
from tests.unit.proposing import proposing
from tests.unit.test_app import Office, running
from tests.unit.test_wire import differences, example

LOOK = "/api/bueros/<id>/schlank`"


def kept(**names: list[str]) -> dict[str, list[str]]:
    return {"plugins": [], "server": [], "skills": [], "werkzeuge": []} | names


def until(true: Callable[[], bool]) -> None:
    """Die Büros werden erst danach neu gelesen."""
    end = time.monotonic() + 5
    while not true():
        assert time.monotonic() < end
        time.sleep(0.005)


class Pc:
    def __init__(self, folder: Path) -> None:
        self.home, self.project, self.own = (folder / name for name in ("ich", "Hafen", "eigenes"))
        self.project.mkdir()
        (self.project / "project.godot").touch()  # Also gibt es hier „Spiel“ und „Grafik“.
        servers = {"mcpServers": {"blender": {"command": "x"}, "notizen": {"command": "x"}}}
        (self.project / ".mcp.json").write_text(json.dumps(servers), encoding="utf-8")
        self.id = office_id(str(self.project))
        self.world = FakeWorld()
        self.ledger = LedgerFile(self.own)
        self.settings = Settings(self.own)
        self.broken = False

    def used(self, session: str, *tools: str) -> None:
        """Diese Sitzung hat diese Werkzeuge je einmal benutzt."""
        self.ledger.open(self.id, NOON)
        uses = [Use(f"{session}-{tool}", NOON, tool) for tool in tools]
        page = Page(session, session, NOON, Mark("", rereads=False, copy=False), (), uses)
        self.ledger.book(self.id, [page])

    @contextmanager
    def opened(self) -> Generator[Office]:
        folders = Folders()
        proposed = proposing()
        offices = AttachedOffices(self.settings, folders, proposed)
        offices.interval = 60  # Von selbst sieht hier niemand nach.
        attachments = OfficeFolders(self.settings, folders, proposed, lambda: (), None)
        if not self.settings.offices():
            attachments.open(str(self.project))

        def used(office: str) -> Any:
            if self.broken:
                raise LedgerError("gesperrt")
            return self.ledger.used(office)

        known = {"s-1": Former("p-1", "Kran", "grafik"), "s-2": Former("p-2", "Tor", None)}
        slimmer = Slimmer(
            ClaudeShelf(self.home, lambda path: path.open("rb")), CountedCalls(used, lambda: known)
        )
        sources = replace(
            self.world.sources(), offices=offices, attachments=attachments, slimmer=slimmer
        )
        with running(Building(sources, lambda: NOON)) as (client, _, _):
            yield Office(client, FakeMailboxes())

    @property
    def path(self) -> str:
        return f"bueros/{self.id}/schlank"

    def look(self, office: Office) -> Any:
        answer = office.client.get(f"/api/{self.path}")
        assert answer.status_code == 200, answer.text
        return answer.json()

    def choose(
        self, office: Office, kept: dict[str, list[str]], **roles: dict[str, list[str]]
    ) -> int:
        rows = [{"rolle": role, "bleibt": each} for role, each in roles.items()]
        return office.says(self.path, an=True, bleibt=kept, rollen=rows)[0]


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def test_the_example_shows_what_comes(pc: Pc) -> None:
    pc.used("s-1", "mcp__blender__bild")
    with pc.opened() as office:
        shown = pc.look(office)
        assert list(differences(example(LOOK), shown)) == []
    with running(Building(*demo(standing_at=62))) as (client, _, _):
        shown = client.get("/api/bueros/mondhafen/schlank").json()
        assert list(differences(example(LOOK), shown)) == []


def test_whatever_was_used_is_proposed_and_the_user_decides(pc: Pc) -> None:
    pc.used("s-1", "mcp__blender__bild", "mcp__blender__szene")
    pc.used("s-2", "WebFetch", "Read")
    with pc.opened() as office:
        shown = pc.look(office)
        assert (shown["an"], shown["gewaehlt"], shown["bleibt"], shown["rollen"]) == (
            False, False, kept(), [],
        )  # fmt: skip
        counts = {(each["art"], each["name"]): each["benutzt"] for each in shown["vorhanden"]}
        assert counts == {
            **{("werkzeuge", name): 0 for name in GROUPS},
            ("server", "blender"): 2,
            ("server", "notizen"): 0,
            ("werkzeuge", "internet"): 1,
        }
        proposed = {
            "bleibt": kept(werkzeuge=["internet"]),
            "rollen": [{"rolle": "Grafik", "bleibt": kept(server=["blender"])}],
        }
        since = NOON.astimezone().isoformat(timespec="seconds")
        assert (shown["vorschlag"], shown["seit"]) == (proposed, since)
        # Zusehen schreibt nichts. Erst der Knopf ändert etwas.
        assert pc.settings.offices()[0].slim == OfficeSlim()
        choice = {"werkzeuge": ["internet"]}
        assert pc.choose(office, choice, Grafik={"server": ["blender"]}, Spiel={}) == 204
        assert pc.settings.offices()[0].slim == OfficeSlim(
            True,
            frozenset({Extra(Kind.TOOL, "internet")}),
            {"Grafik": frozenset({Extra(Kind.SERVER, "blender")})},
        )
        until(lambda: pc.look(office)["an"])
        shown = pc.look(office)
        assert (shown["gewaehlt"], shown["rollen"]) == (True, proposed["rollen"])
    # Im Projekt steht davon nichts.
    assert [path.name for path in sorted(pc.project.iterdir())] == [".mcp.json", "project.godot"]


def test_a_role_that_is_gone_is_not_shown(pc: Pc) -> None:
    with pc.opened() as office:
        blender = {"server": ["blender"]}
        assert pc.choose(office, {}, Grafik=blender, Weg=blender) == 204
    with pc.opened() as office:
        assert [row["rolle"] for row in pc.look(office)["rollen"]] == ["Grafik"]


def test_without_numbers_there_is_no_proposal(pc: Pc) -> None:
    with pc.opened() as office:
        assert (pc.look(office)["vorschlag"], pc.look(office)["seit"]) == (None, None)
    pc.used("s-1")
    with pc.opened() as office:
        assert pc.look(office)["vorschlag"] is None  # Hier hat noch niemand etwas benutzt.
    pc.used("s-1", "WebFetch")
    pc.broken = True
    with pc.opened() as office:
        assert pc.look(office)["vorschlag"] is None
    pc.broken = False
    pc.world.spending.hint = "liest ältere Protokolle noch ein, die Zahlen steigen noch"
    with pc.opened() as office:
        # Was noch nicht gelesen ist, sähe aus wie ungenutzt.
        assert pc.look(office)["vorschlag"] is None


def test_what_cannot_be_read_is_named(pc: Pc) -> None:
    (pc.project / ".mcp.json").write_text("kaputt", encoding="utf-8")
    with pc.opened() as office:
        assert pc.look(office)["unlesbar"] == [".mcp.json"]


def test_every_refusal_says_why(pc: Pc) -> None:
    with pc.opened() as office:
        gone = office.client.get("/api/bueros/weg/schlank")
        words = {"detail": "Dieses Büro gibt es nicht mehr."}
        assert (gone.status_code, gone.json()) == (404, words)
        assert office.says("bueros/weg/schlank", an=True, bleibt={}) == (404, words)
        assert pc.choose(office, {"server": [""]}) == 422
        (pc.own / "einstellungen.json").write_text("kaputt", encoding="utf-8")
        assert pc.choose(office, {}) == 503


def test_without_its_folder_nobody_knows_what_is_there(pc: Pc) -> None:
    with pc.opened():
        pass
    for path in pc.project.iterdir():
        path.unlink()
    pc.project.rmdir()
    with pc.opened() as office:
        answer = office.client.get(f"/api/{pc.path}")
        assert (answer.status_code, "nicht da" in answer.text) == (409, True)


def test_the_demo_has_something_to_choose_from() -> None:
    with running(Building(*demo(standing_at=62))) as (client, _, _):
        harbour = client.get("/api/bueros/mondhafen/schlank").json()
        assert harbour["vorschlag"]["bleibt"]["plugins"] == ["baukasten@werkstatt"]
        grafik = {"rolle": "Grafik", "bleibt": kept(server=["blender"], skills=["kartenstil"])}
        assert grafik in harbour["vorschlag"]["rollen"]
        path = "bueros/mondhafen/schlank"
        office = Office(client, FakeMailboxes())
        assert office.says(path, an=True, bleibt={"server": ["blender"]}) == (204, None)
        until(lambda: client.get(f"/api/{path}").json()["an"])
        assert client.get("/api/bueros/vereinsseite/schlank").json()["vorschlag"] is None
