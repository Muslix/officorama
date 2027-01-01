"""Die Mediathek über echtes HTTP, mit echten Dateien, echtem Git und echten Einstellungen."""

import asyncio
import json
import os
import threading
import time
from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from dataclasses import replace
from io import BytesIO, FileIO
from pathlib import Path
from typing import Any, BinaryIO, cast

import httpx2
import pytest
from PIL import Image

from officorama.__main__ import with_demo_media
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.web_media import CHUNK
from officorama.buero.application.building import Building
from officorama.buero.application.showing import Showing
from officorama.buero.domain.readings import Checkout
from officorama.git.domain.repository import Commit, Repository
from officorama.mediathek.adapters.appraisal_files import AppraisalFiles
from officorama.mediathek.adapters.demo_media import MEDIA, DemoMedia
from officorama.mediathek.adapters.demo_versions import DemoVersions
from officorama.mediathek.adapters.git_versions import GitVersions
from officorama.mediathek.adapters.measures import measure
from officorama.mediathek.adapters.pillow_previews import PillowPreviews
from officorama.mediathek.adapters.project_media import ProjectMedia
from officorama.mediathek.application import browsing, comparing
from officorama.mediathek.application.appraising import Appraisals
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.domain.media import File, Opened
from officorama.mediathek.domain.order import MOST_ADDED, Order
from officorama.mediathek.domain.refusals import FolderRefusedError, GoneError
from officorama.mediathek.domain.sprites import LARGEST_DESCRIPTION
from officorama.mediathek.domain.versions import Past
from officorama.shared.language import Language
from officorama.shared.office import office_id
from officorama.shared.roles import Part
from officorama.team.domain.team import Role, Team
from tests.unit.media import picture, put, settle, sound
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeMailboxes
from tests.unit.proposing import proposing
from tests.unit.repo import Repo
from tests.unit.test_app import Office, running
from tests.unit.test_wire import differences, example

LIST = "/api/bueros/<id>/mediathek`"
DETAILS = "/api/bueros/<id>/mediathek/eintraege/<id>`"
BUILD = "/api/bueros/<id>/mediathek/eintraege/<id>/aufbau`"
SHELF = "/api/bueros/<id>/mediathek/regal`"
TIDYING = "/api/bueros/<id>/mediathek/aufraeumen`"
SPRITE = "assets/units/rover"


def nothing(_: File) -> None: ...


class Media(ProjectMedia):
    """Zählt, wie oft alles gelesen wird, und verliert auf Wunsch Dateien."""

    finds = 0

    def __init__(self, folder: Path, there: Callable[[Iterable[str]], frozenset[str]]) -> None:
        super().__init__(folder, lambda path: path.open("rb"), there)
        self.before_open: Callable[[File], None] = nothing

    def open_with(self, open_file: Callable[[Path], BinaryIO]) -> None:
        self._open = open_file

    def find(self, order: Order) -> Any:
        self.finds += 1
        return super().find(order)

    def open(self, file: File, order: Order) -> Opened:
        self.before_open(file)
        return super().open(file, order)


class FakeExplorer:
    def __init__(self) -> None:
        self.shown: list[Path] = []
        self.works = True

    def show(self, file: Path) -> None:
        if not self.works:
            raise OSError
        self.shown.append(file)


class Pc:
    def __init__(self, folder: Path) -> None:
        self.repo = Repo(folder / "Hafen")
        self.project = self.repo.folder
        self.outside = folder / "Filme"
        self.settings = Settings(folder / "eigenes")
        self.id = office_id(str(self.project))
        self.world = FakeWorld()
        folders = Folders()
        self.media = Media(self.project, folders.there)
        self.now = 0.0
        self.explorer = FakeExplorer()
        self.browsing = Browsing(
            lambda _: self.media,
            PillowPreviews(folder / "eigenes" / "vorschau"),
            measure,
            lambda: self.now,
            self.explorer,
            lambda _: GitVersions(self.project, folder / "eigenes" / "frueher"),
        )
        self.saved = folder / "eigenes" / "ansehen"
        self.appraisals = Appraisals(AppraisalFiles(self.saved), lambda: NOON)
        proposed = proposing()
        self.offices = AttachedOffices(self.settings, folders, proposed)
        self.offices.interval = 60  # Von selbst sieht hier niemand nach.
        self.attachments = OfficeFolders(self.settings, folders, proposed, lambda: (), None)
        self.attachments.open(str(self.project))

    @contextmanager
    def opened(self) -> Generator[Office]:
        sources = replace(
            self.world.sources(),
            offices=self.offices,
            attachments=self.attachments,
            media=self.browsing,
            appraisals=self.appraisals,
        )
        with running(Building(sources, lambda: NOON)) as (client, _, _):
            yield Office(client, FakeMailboxes())

    @property
    def path(self) -> str:
        return f"bueros/{self.id}/mediathek"

    def ask(self, office: Office, path: str = "", **headers: str) -> httpx2.Response:
        return office.client.get(f"/api/{self.path}{path}", headers=headers)

    def list(self, office: Office) -> Any:
        answer = self.ask(office)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def until(self, office: Office, true: Callable[[Any], bool]) -> Any:
        """Die Büros werden erst nach einer Änderung neu gelesen."""
        end = time.monotonic() + 5
        while not true(found := self.list(office)):
            assert time.monotonic() < end
            time.sleep(0.005)
        return found


@pytest.fixture
def pc(own_settings: Path) -> Pc:
    return Pc(own_settings)


def files(found: Any) -> dict[str, str]:
    """Je Dateiname die Kennung."""
    return {
        file["name"]: file["id"]
        for group in found["gruppen"]
        for entry in group["eintraege"]
        for file in entry["dateien"]
    }


def entries(found: Any) -> dict[str, Any]:
    return {entry["name"]: entry for group in found["gruppen"] for entry in group["eintraege"]}


def test_the_list_and_what_it_says_about_a_thing(pc: Pc) -> None:
    put(pc.project, f"{SPRITE}/body_color.png", f"{SPRITE}/body_shadow.png", data=picture(20, 10))
    put(pc.project, f"{SPRITE}/rover.json", data=b'{"sheets": {}}')
    put(pc.project, "docs/grafik/UEBERGABE.md")
    put(pc.project, "assets/CREDITS.md", data=b"| Datei | Quelle | Lizenz |\n|---|---|---|\n")
    put(
        pc.project,
        "CREDITS.md",
        data=b"| Datei | Quelle | Lizenz |\n|---|---|---|\n| tor.wav | Kai | CC0 |",
    )
    pc.repo.commit("assets/klang/tor.wav", sound(0.5), 3)
    art = person("p1", pc.id, name="Mira", role="Grafik")
    pc.world.people.answer = (art,)
    team = Team(roles=(Role("Grafik", "grafik"),))
    pc.world.teams.answer = {pc.id: team}
    with pc.opened() as office:
        found = pc.list(office)
        assert list(differences(example(LIST), found)) == []
        assert found["vollstaendig"] is True
        assert [group["name"] for group in found["gruppen"]] == ["klang", "units"]
        rover, gate = entries(found)["rover"], entries(found)["tor"]
        assert (rover["art"], rover["ordner"], len(rover["dateien"])) == ("sprite", "rover", 2)

        look = pc.ask(office, f"/eintraege/{rover['id']}").json()
        assert list(differences(example(DETAILS), look)) == []
        assert (look["dateien"][0]["breite"], look["dateien"][0]["hoehe"]) == (20, 10)
        assert (look["commit"]["person"], look["commit"]["rolle"]) == ("p1", "Grafik")
        assert (look["uncommittet"], look["quelle"]) == (False, None)
        look = pc.ask(office, f"/eintraege/{gate['id']}").json()
        assert (look["dateien"][0]["dauer"], look["quelle"], look["lizenz"]) == (0.5, "Kai", "CC0")
        assert pc.ask(office, "/eintraege/fremd").status_code == 404


def test_a_fresh_commit_belongs_to_who_works_in_its_worktree(pc: Pc) -> None:
    pc.repo.commit("a.png", b"x", 0)
    commit = pc.repo.head()
    row = Commit(commit, NOON, "a", worktree="D:/w")
    other = replace(row, id="0" * 40)
    checkout = Checkout(Repository(NOON, commits=(other, row)), {commit: ("p2",)})
    pc.world.people.answer = (person("p1", pc.id), person("p2", pc.id))
    pc.world.checkouts.answer = {pc.id: checkout}
    with pc.opened() as office:
        entry = entries(pc.list(office))["a"]["id"]
        look = pc.ask(office, f"/eintraege/{entry}").json()
        assert look["commit"]["person"] == "p2"
        # Dann sieht das Git-Büro ihn nicht mehr, und unter `docs` steht nichts: Es war das Team.
        pc.world.checkouts.answer = {pc.id: replace(checkout, repository=Repository(NOON))}
        end = time.monotonic() + 5
        while pc.ask(office, f"/eintraege/{entry}").json()["commit"]["person"] is not None:
            assert time.monotonic() < end


def test_details_when_files_vanish_meanwhile(pc: Pc) -> None:
    put(pc.project, "a_color.png", "a_shadow.png", data=picture())
    put(pc.project, "CREDITS.md", data=b"- a_color.png von Kai\n")
    with pc.opened() as office:
        entry = entries(pc.list(office))["a"]["id"]
        (pc.project / "a_shadow.png").unlink()
        (pc.project / "CREDITS.md").unlink()
        look = pc.ask(office, f"/eintraege/{entry}").json()
        assert [file["breite"] for file in look["dateien"]] == [8, None]
        assert (look["commit"], look["uncommittet"], look["quelle"]) == (None, True, None)


def test_credits_from_elsewhere_and_from_a_broken_drive(pc: Pc) -> None:
    put(pc.project, "assets/units/panzer.png", "addons/kit/tor.png", data=picture())
    put(pc.project, "addons/kit/CREDITS.md", data=b"- `*.png` von Kit, CC0\n")
    with pc.opened() as office:

        def licence(name: str) -> str | None:
            answer = pc.ask(office, f"/eintraege/{entries(pc.list(office))[name]['id']}")
            assert answer.status_code == 200
            return answer.json()["lizenz"]

        assert (licence("tor"), licence("panzer")) == ("CC0", None)

        class Broken(FileIO):
            def read(self, size: int | None = -1, /) -> bytes:
                raise OSError

        def opened(path: Path) -> BinaryIO:
            return cast("BinaryIO", Broken(path)) if path.suffix == ".md" else path.open("rb")

        pc.media.open_with(opened)
        assert licence("tor") is None


def test_the_shelf_says_how_much_there_is_and_what_is_new(pc: Pc) -> None:
    put(pc.project, f"{SPRITE}/body_color.png", f"{SPRITE}/rover.json", data=b'{"sheets": {}}')
    put(pc.project, "a.png", "b.png", "logo.svg", "tor.wav", "film.mp4")
    for age, name in enumerate(("film.mp4", "b.png", "tor.wav", "logo.svg", "a.png")):
        os.utime(pc.project / name, (1000 - age, 1000 - age))
    settle(pc.project)
    with pc.opened() as office:
        shelf = pc.ask(office, "/regal").json()
        assert list(differences(example(SHELF), shelf)) == []
        assert (shelf["bilder"], shelf["klaenge"], shelf["filme"]) == (4, 1, 1)
        assert [each["name"] for each in shelf["neueste"]] == ["rover", "b", "logo"]
        assert shelf["neueste"][0]["datei"]["name"] == "body_color.png"
        # Danach zu sehen, kostet kein neues Lesen.
        assert pc.ask(office, "/regal").json() == shelf
        assert pc.media.finds == 1
        # Daran merkt die Seite, dass sich irgendeine Ebene oder die JSON geändert hat.
        rover = entries(pc.list(office))["rover"]
        assert [shelf["neueste"][0][key] for key in ("geaendert", "beschrieben")] == [
            rover["geaendert"],
            rover["beschrieben"],
        ]
        assert shelf["neueste"][1]["beschrieben"] is None
        assert office.client.get("/api/bueros/fremd/mediathek/regal").status_code == 204
        (pc.project / ".git/HEAD").write_text("kaputt", encoding="utf-8")
        pc.now = browsing.TRUSTED
        assert pc.ask(office, "/regal").status_code == 204


def test_the_explorer_shows_a_file_of_the_list(pc: Pc) -> None:
    put(pc.project, "Bild, neu/a_color.png", "Bild, neu/a_shadow.png", "b.png", data=picture())
    with pc.opened() as office:
        found = pc.list(office)
        entry, ids = entries(found)["a"]["id"], files(found)

        def show(file: str, entry: str = entry) -> tuple[int, Any]:
            return office.says(f"{pc.path}/eintraege/{entry}/zeigen", datei=file)

        assert show(ids["a_shadow.png"])[0] == 204
        assert pc.explorer.shown == [pc.project / "Bild, neu" / "a_shadow.png"]
        for file, of in ((ids["b.png"], entry), ("../b.png", entry), (ids["b.png"], "fremd")):
            assert show(file, of)[0] == 404
        # Ohne das Kennzeichen der eigenen Seite geht es nicht.
        path = f"/api/{pc.path}/eintraege/{entry}/zeigen"
        assert office.client.post(path, json={"datei": ids["a_color.png"]}).status_code == 403
        pc.explorer.works = False
        assert show(ids["a_color.png"]) == (
            503,
            {"detail": "Der Explorer ließ sich hier nicht öffnen."},
        )
        (pc.project / "Bild, neu" / "a_color.png").unlink()
        assert show(ids["a_color.png"])[0] == 404
        assert len(pc.explorer.shown) == 1


def test_a_group_with_a_strange_digit_can_be_renamed_again(pc: Pc) -> None:
    put(pc.project, "units/raster_10².png")
    with pc.opened() as office:
        [group] = pc.list(office)["gruppen"]
        path = f"{pc.path}/gruppen/{group['id']}/name"
        for name in ("Teil ②", "units"):
            assert office.says(path, name=name)[0] == 204
            pc.until(office, lambda each, name=name: each["gruppen"][0]["name"] == name)


def test_the_page_gets_only_what_the_list_names(pc: Pc) -> None:
    put(pc.project, "a.png", data=picture())
    put(pc.project, ".env", "geheim.txt", "daten.json")
    with pc.opened() as office:
        ids = files(pc.list(office))
        assert set(ids) == {"a.png"}
        answer = pc.ask(office, f"/dateien/{ids['a.png']}")
        assert (answer.content, answer.headers["Content-Type"]) == (picture(), "image/png")
        # Keine fremde Seite darf es einbinden, und kein Browser etwas anderes daraus machen.
        assert answer.headers["Cross-Origin-Resource-Policy"] == "same-origin"
        assert answer.headers["X-Content-Type-Options"] == "nosniff"
        assert "Content-Disposition" not in answer.headers
        for path in ("geheim.txt", ".env", "..%2F..%2Fgeheim.txt", "a.png", File(".env", 1, 0).id):
            for tail in ("", "/vorschau"):
                assert pc.ask(office, f"/dateien/{path}{tail}").status_code == 404
        strange = office.client.get(
            f"/api/{pc.path}/dateien/{ids['a.png']}", headers={"Host": "boese.example"}
        )
        assert strange.status_code == 403
        assert office.client.get("/api/bueros/fremd/mediathek").status_code == 404


def test_svg_is_never_a_page(pc: Pc) -> None:
    put(pc.project, "logo.svg", data=b"<svg xmlns='http://www.w3.org/2000/svg'/>")
    with pc.opened() as office:
        file = files(pc.list(office))["logo.svg"]
        answer = pc.ask(office, f"/dateien/{file}")
        assert answer.headers["Content-Type"] == "image/svg+xml"
        assert answer.headers["Content-Disposition"] == "attachment"
        assert "default-src 'self'" in answer.headers["Content-Security-Policy"]
        refused = pc.ask(office, f"/dateien/{file}/vorschau")
        assert (refused.status_code, refused.json()["detail"]) == (
            422,
            "Davon gibt es kein Vorschaubild.",
        )


@pytest.mark.parametrize(
    ("wanted", "status", "part"),
    [
        ("bytes=0-3", 206, slice(0, 4)),
        ("bytes=5-", 206, slice(5, None)),
        ("bytes=-3", 206, slice(-3, None)),
        ("bytes=2-99999999", 206, slice(2, None)),
        ("bytes=-99999999", 206, slice(0, None)),
        ("bytes=-", 200, slice(0, None)),
        ("bytes=0-1,3-4", 200, slice(0, None)),
        pytest.param(f"bytes=0-{'9' * 5000}", 200, slice(0, None), id="riesig"),
    ],
)
def test_the_browser_can_jump_in_a_film(pc: Pc, wanted: str, status: int, part: slice) -> None:
    film = bytes(range(256)) * (CHUNK // 256 + 1)
    put(pc.project, "film.mp4", data=film)
    with pc.opened() as office:
        path = f"/dateien/{files(pc.list(office))['film.mp4']}"
        answer = pc.ask(office, path, Range=wanted)
        assert (answer.status_code, answer.content == film[part]) == (status, True)
        assert ("Content-Range" in answer.headers) is (status == 206)
        for beyond in ("bytes=99999999-", "bytes=5-2", "bytes=-0"):
            refused = pc.ask(office, path, Range=beyond)
            assert refused.status_code == 416
            assert refused.headers["Content-Range"] == f"bytes */{len(film)}"


def test_a_file_that_vanishes_or_shrinks_while_reading(
    pc: Pc, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(pc.project, "a.png", "b.png", data=picture() * 40_000)
    with pc.opened() as office:
        ids = files(pc.list(office))
        (pc.project / "a.png").unlink()
        for tail in ("", "/vorschau"):
            gone = pc.ask(office, f"/dateien/{ids['a.png']}{tail}")
            assert (gone.status_code, gone.json()["detail"]) == (404, "Das ist nicht mehr da.")

        class Shrinks(BytesIO):
            """Zwischen dem Öffnen und dem Lesen kürzt jemand die Datei."""

            def fileno(self) -> int:
                return whole.fileno()

        def shrunk(_: Path) -> BytesIO:
            return Shrinks(b"kurz")

        with (pc.project / "b.png").open("rb") as whole:
            monkeypatch.setattr(pc.media, "_open", shrunk)
            with pytest.raises(httpx2.RemoteProtocolError):
                pc.ask(office, f"/dateien/{ids['b.png']}")
        assert pc.ask(office).status_code == 200


def test_previews_are_made_once(pc: Pc) -> None:
    put(pc.project, "a.png", data=picture(900, 600))
    put(pc.project, "b.png", data=b"kaputt")
    put(pc.project, "c.wav", data=sound())
    with pc.opened() as office:
        ids = files(pc.list(office))
        first = pc.ask(office, f"/dateien/{ids['a.png']}/vorschau")
        assert (first.status_code, first.headers["Content-Type"]) == (200, "image/webp")

        def fail(_: File) -> None:
            raise AssertionError("Die Datei wird dafür nicht noch einmal gebraucht")

        pc.media.before_open = fail
        assert pc.ask(office, f"/dateien/{ids['a.png']}/vorschau").content == first.content
        pc.media.before_open = nothing
        for broken in ("b.png", "c.wav"):
            assert pc.ask(office, f"/dateien/{ids[broken]}/vorschau").status_code == 422


def test_only_one_preview_at_a_time(pc: Pc) -> None:
    put(pc.project, *(f"{name}.png" for name in "abcd"), data=picture(400, 400))
    opened: list[str] = []
    busy, most = 0, 0

    def before(file: File) -> None:
        nonlocal busy, most
        busy += 1
        most = max(most, busy)
        opened.append(file.name)
        time.sleep(0.02)
        busy -= 1

    with pc.opened() as office:
        ids = files(pc.list(office))
        pc.media.before_open = before
        wanted = [*ids.values(), *ids.values()]  # Zwei Kacheln fragen nach demselben Bild.
        answers: list[int] = []

        def ask(file: str) -> None:
            answers.append(pc.ask(office, f"/dateien/{file}/vorschau").status_code)

        threads = [threading.Thread(target=ask, args=(file,)) for file in wanted]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
    assert answers == [200] * 8
    assert (most, sorted(opened)) == (1, ["a.png", "b.png", "c.png", "d.png"])


def described(cols: int, **more: object) -> bytes:
    sheet = {"cols": cols, "col_meaning": "frame", "fps": 5} | more
    return json.dumps({"cell_size": [10, 20], "sheets": {"walk": sheet}}).encode()


def test_how_a_sprite_is_put_together(pc: Pc) -> None:
    put(pc.project, f"{SPRITE}/walk_color.png", data=picture(20, 20))
    put(pc.project, f"{SPRITE}/rover.json", data=described(2))
    put(pc.project, "allein.png", data=picture())
    with pc.opened() as office:
        found = entries(pc.list(office))
        rover = found["rover"]
        assert rover["beschrieben"]
        assert found["allein"]["beschrieben"] is None
        path = f"/eintraege/{rover['id']}/aufbau"
        build = pc.ask(office, path).json()
        assert list(differences(example(BUILD), build)) == []
        assert build["grund"] is None
        [walk] = build["boegen"]
        assert walk["ebenen"] == {
            "color": rover["dateien"][0]["id"],
            "shadow": None,
            "team": None,
            "glow": None,
        }
        assert walk["ablauf"] == {"bilder": [0, 1], "fps": 5.0, "schleife": True}
        assert walk["bilder"] == [[[0, 0, 10, 20, 0, 0]], [[10, 0, 10, 20, 0, 0]]]
        assert (walk["szenen"], build["hinweis"], build["dateien"]) == (None, None, [])
        for kind in ("aufbau", "vorschau"):
            for other in ("fremd", found["allein"]["id"]):
                assert pc.ask(office, f"/eintraege/{other}/{kind}").status_code == 404

        # Zu groß ist wie kaputt: Gelesen wird sie dann nicht.
        put(pc.project, f"{SPRITE}/rover.json", data=described(2) + b" " * LARGEST_DESCRIPTION)
        pc.list(office)
        assert "lässt sich nicht lesen" in pc.ask(office, path).json()["grund"]


def test_a_work_scene_lies_on_its_building(pc: Pc) -> None:
    stage = {"loop": {"from": 1, "state": 0, "sound": [[0, "tor"]], "hold": [1, 2]}}
    sheet = {"pieces": [[], [[10, 0, 3, 20, 0, 0]]], "clips": [{"from": 0}]} | {
        "stages": [{}, stage]
    }
    state = {"cols": 1, "col_meaning": "state", "cell_size": [4, 20]}
    top = {"cell_size": [10, 20], "sheets": {"work": sheet, "state": state}}
    put(pc.project, "bau/halle_work_color.png", data=picture(20, 20))
    put(pc.project, "bau/halle_work_state_color.png", data=picture(4, 20))
    put(pc.project, "bau/halle_work.json", data=json.dumps(top).encode())
    put(pc.project, "bau/halle_color.png", data=picture(10, 20))
    with pc.opened() as office:
        found = entries(pc.list(office))
        path = f"/eintraege/{found['halle_work']['id']}"
        build = pc.ask(office, f"{path}/aufbau").json()
        assert list(differences(example(BUILD), build)) == []
        idle, work = build["boegen"]
        # Die Dateien des Gebäudes gehören einem anderen Eintrag. Die Seite bekommt sie dazu.
        assert build["dateien"] == found["halle"]["dateien"]
        assert idle["ebenen"]["color"] == found["halle"]["dateien"][0]["id"]
        assert (work["darueber"], build["hinweis"]) == (True, None)
        empty = {"gewicht": 1.0, "wiederholen": True, "pause": [0.0, 0.0], "klaenge": []}
        scenes = work["szenen"]
        assert scenes["zustaende"].pop("bilder") == [[[0, 0, 4, 20, 0, 0]]]
        assert scenes["leerlauf"] == [{"von": 0, "bilder": 1, "zustand": None} | empty]
        assert scenes["stufen"][1] == {
            "ab": 0.0,
            "einstieg": None,
            "schleifen": [
                {"von": 1, "bilder": 1, "zustand": 0, "gewicht": 1.0, "wiederholen": True}
                | {"pause": [1.0, 2.0], "klaenge": [{"bild": 0, "name": "tor"}]}
            ],
            "szenen": [],
            "einlagen": [],
        }
        small = pc.ask(office, f"{path}/vorschau").content

        # Ändert sich nur das Gebäude, ändern sich Kachel und Zeit der Arbeit mit.
        put(pc.project, "bau/halle_color.png", data=picture(10, 20, mode="L"))
        after = entries(pc.list(office))["halle_work"]
        assert after["geaendert"] == found["halle_work"]["geaendert"]
        assert pc.ask(office, f"{path}/vorschau").content != small

        put(pc.project, "bau/halle_color.png", data=picture(12, 20))
        pc.list(office)
        said = pc.ask(office, f"{path}/aufbau").json()["hinweis"]
        assert "„halle“ passt nicht zu den Zellen" in said


def test_a_work_scene_whose_building_loses_its_json(pc: Pc) -> None:
    put(pc.project, "bau/halle_work_color.png", data=picture(20, 20))
    put(pc.project, "bau/halle_work.json", data=described(2).replace(b"walk", b"work"))
    put(pc.project, "bau/halle_color.png", data=picture(10, 20))
    put(pc.project, "bau/halle.json", data=described(1).replace(b"walk", b"idle"))
    with pc.opened() as office:
        path = f"/eintraege/{entries(pc.list(office))['halle_work']['id']}/aufbau"
        whole = pc.ask(office, path).json()
        assert [sheet["name"] for sheet in whole["boegen"]] == ["idle", "work"]
        (pc.project / "bau/halle.json").unlink()
        # Dann gilt das Gebäude als eines ohne JSON.
        assert pc.ask(office, path).json() == whole


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (b'{"sheets": ', "lässt sich nicht lesen"),
        (b'{"sheets": {}}', "nennt keine Bögen"),
        (described(3), "walk_color.png ist 20 × 20 Pixel groß. Nach der JSON müssten es 30 × 20"),
        (described(2, passes=["glow"]), "walk_color.png fehlt"),
        (described(2, cell_size=[]), "nicht verständlich"),
        (described(2, stages=["Bau"]), "Arbeitsszene"),
    ],
)
def test_why_a_sprite_stays_a_sheet(pc: Pc, data: bytes, words: str) -> None:
    put(pc.project, f"{SPRITE}/walk_color.png", data=picture(20, 20))
    put(pc.project, f"{SPRITE}/rover.json", data=data)
    with pc.opened() as office:
        rover = entries(pc.list(office))["rover"]
        build = pc.ask(office, f"/eintraege/{rover['id']}/aufbau").json()
        assert words in build["grund"]
        # Die Kachel zeigt dann das Bild wie jedes andere.
        small = pc.ask(office, f"/eintraege/{rover['id']}/vorschau")
        plain = pc.ask(office, f"/dateien/{rover['dateien'][0]['id']}/vorschau")
        assert (small.status_code, small.content) == (200, plain.content)


def test_the_tile_of_a_sprite_is_made_once_and_anew_when_the_json_changes(pc: Pc) -> None:
    put(pc.project, f"{SPRITE}/walk_color.png", data=picture(20, 20))
    put(pc.project, f"{SPRITE}/rover.json", data=described(2))
    opened: list[str] = []
    with pc.opened() as office:
        path = f"/eintraege/{entries(pc.list(office))['rover']['id']}/vorschau"
        pc.media.before_open = lambda file: opened.append(file.name)

        def size() -> tuple[int, int]:
            answer = pc.ask(office, path)
            assert (answer.status_code, answer.headers["Content-Type"]) == (200, "image/webp")
            return Image.open(BytesIO(answer.content)).size

        assert size() == (10, 20)
        assert "rover.json" in opened
        opened.clear()
        assert size() == (10, 20)
        assert opened == []
        put(pc.project, f"{SPRITE}/rover.json", data=described(1))
        put(pc.project, f"{SPRITE}/rover.json", data=described(1, cell_size=[20, 20]))
        pc.list(office)
        assert size() == (20, 20)


def test_two_tiles_ask_for_the_same_sprite(pc: Pc) -> None:
    put(pc.project, f"{SPRITE}/walk_color.png", data=picture(20, 20))
    put(pc.project, f"{SPRITE}/rover.json", data=described(2))
    order = Order()
    library = pc.browsing.open(str(pc.project), order)
    [entry] = library.entries
    first = pc.browsing.draw_sprite(str(pc.project), order, entry)
    # Während die zweite wartete, ist es entstanden.
    assert pc.browsing.draw_sprite(str(pc.project), order, entry) == first


def test_an_open_media_library_notices_changes_cheaply(pc: Pc) -> None:
    put(pc.project, "bilder/a.png")
    settle(pc.project)
    with pc.opened() as office:
        mark = pc.list(office)["stand"]
        assert pc.media.finds == 1
        for _ in range(3):
            unchanged = pc.ask(office, f"?stand={mark}")
            assert (unchanged.status_code, unchanged.content) == (204, b"")
        assert pc.media.finds == 1
        put(pc.project, "bilder/b.png")
        changed = pc.ask(office, f"?stand={mark}").json()
        assert (set(files(changed)), pc.media.finds) == ({"a.png", "b.png"}, 2)
        # Ein ganz neuer Ordner neben Ordnern ohne Medien fällt erst beim nächsten ganzen Lesen auf.
        put(pc.project, "code/x.gd")
        settle(pc.project)
        pc.ask(office, f"?stand={changed['stand']}")
        put(pc.project, "code/tief/c.png")
        assert pc.ask(office, f"?stand={changed['stand']}").status_code == 204
        pc.now += browsing.TRUSTED
        assert "c.png" in files(pc.ask(office, f"?stand={changed['stand']}").json())
        put(pc.project, "code/tief/noch/d.png")
        assert "d.png" in files(pc.list(office))  # Wer sie öffnet, bekommt immer alles.


def test_after_a_restart_the_page_may_ask_right_away(pc: Pc) -> None:
    put(pc.project, "a.png", data=picture())
    with pc.opened() as office:
        file = File("a.png", 1, 1).id
        assert pc.ask(office, f"/dateien/{file}").status_code == 200
        assert pc.media.finds == 1


def test_arranging_folders(pc: Pc) -> None:
    put(pc.project, "assets/units/a.png", "output/b.png")
    put(pc.outside, "c.webm")

    def groups(found: Any) -> dict[str, str]:
        return {group["name"]: group["id"] for group in found["gruppen"]}

    def says(office: Office, path: str, **body: object) -> int:
        return office.says(f"{pc.path}/{path}", **body)[0]

    with pc.opened() as office:
        ids = groups(pc.list(office))
        assert set(ids) == {"output", "units"}
        hidden = files(pc.list(office))["b.png"]
        assert says(office, f"gruppen/{ids['output']}/ausblenden") == 204
        found = pc.until(office, lambda each: "output" not in groups(each))
        assert [group["name"] for group in found["ausgeblendet"]] == ["output"]
        assert pc.ask(office, f"/dateien/{hidden}").status_code == 404
        assert says(office, f"gruppen/{ids['units']}/name", name=" Einheiten ") == 204
        pc.until(office, lambda each: "Einheiten" in groups(each))
        assert says(office, "ordner", ordner=f'"{pc.outside}"') == 204
        added = groups(pc.until(office, lambda each: "Filme" in groups(each)))["Filme"]

        saved = json.loads((pc.outside.parent / "eigenes/einstellungen.json").read_bytes())
        assert saved["bueros"][0]["mediathek"] == {
            "ausgeblendet": ["output"],
            "namen": {"assets/units": "Einheiten"},
            "dazu": [pc.outside.as_posix()],
        }

        pc.outside.rename(pc.outside.with_name("weg"))
        found = pc.until(office, lambda each: "Filme" not in groups(each))
        assert [group["name"] for group in found["fehlt"]] == ["Filme"]
        assert says(office, f"gruppen/{added}/entfernen") == 204
        pc.until(office, lambda each: not each["fehlt"])
        assert says(office, f"gruppen/{ids['output']}/einblenden") == 204
        assert says(office, f"gruppen/{ids['units']}/name", name="") == 204
        found = pc.until(office, lambda each: groups(each) == ids)
        assert found["ausgeblendet"] == []
        assert pc.settings.offices()[0].media == Order()
        # Am Projekt hat sich davon nichts geändert.
        assert sorted(path.name for path in pc.project.rglob("*.png")) == ["a.png", "b.png"]


def test_what_does_not_work_when_arranging(pc: Pc) -> None:
    put(pc.project, "a.png")
    with pc.opened() as office:
        [group] = pc.list(office)["gruppen"]
        assert group["name"] == "Ganz oben im Projekt"
        status, body = office.says(f"{pc.path}/ordner", ordner=str(pc.outside))
        assert (status, "nimmt die Mediathek nicht dazu" in str(body)) == (422, True)
        assert office.says(f"{pc.path}/gruppen/fremd/ausblenden")[0] == 404
        # Entfernen lässt sich nur, was jemand dazunahm. Ihr Name bleibt.
        assert office.says(f"{pc.path}/gruppen/{group['id']}/name", name="Lose")[0] == 204
        assert office.says(f"{pc.path}/gruppen/{group['id']}/entfernen")[0] == 404
        assert pc.settings.offices()[0].media == Order().rename("", "Lose")
        assert office.says(f"{pc.path}/gruppen/{group['id']}/name", name="x" * 81)[0] == 422
        full = Order(added=tuple(f"E:/{number}" for number in range(MOST_ADDED)))
        pc.attachments.change(pc.id, lambda each: replace(each, media=full))
        pc.outside.mkdir()
        assert office.says(f"{pc.path}/ordner", ordner=str(pc.outside))[0] == 422
        (pc.outside.parent / "eigenes/einstellungen.json").write_text("{", encoding="utf-8")
        status, body = office.says(f"{pc.path}/gruppen/{group['id']}/ausblenden")
        assert (status, "ließ sich nicht speichern" in str(body)) == (503, True)
        refused = office.client.post(f"/api/{pc.path}/ordner", json={"ordner": "E:/x"})
        assert refused.status_code == 403  # Ohne Kennzeichen der eigenen Seite.


def test_what_there_is_to_tidy_up(pc: Pc) -> None:
    put(pc.project, "art/alt.png", data=picture())
    put(pc.project, "spiel.gd", data=b'play("funk.ogg")')
    before = {path: path.read_bytes() for path in pc.project.rglob("*") if path.is_file()}

    def findings(office: Office) -> dict[str, Any]:
        found = pc.ask(office, "/aufraeumen")
        assert found.status_code == 200, found.text
        assert list(differences(example(TIDYING), found.json())) == []
        return {each["name"]: each for each in found.json()["befunde"]}

    def until(office: Office, settled: bool) -> None:
        end = time.monotonic() + 5
        while findings(office)["alt"]["in_ordnung"] is not settled:
            assert time.monotonic() < end
            time.sleep(0.005)

    with pc.opened() as office:
        found = findings(office)
        assert {name: each["art"] for name, each in found.items()} == {
            "alt": "unbenutzt",
            "funk.ogg": "unvollstaendig",
        }
        assert found["funk.ogg"]["genannt_in"] == ["spiel.gd"]
        assert found["alt"]["eintrag"] == entries(pc.list(office))["alt"]["id"]
        path = f"{pc.path}/aufraeumen/{found['alt']['id']}"
        assert office.says(f"{path}/in-ordnung") == (204, None)
        until(office, settled=True)
        kept = json.loads((pc.project.with_name("eigenes") / "einstellungen.json").read_bytes())
        assert "unbenutzt:art/alt.png" in json.dumps(kept)
        assert office.says(f"{path}/wieder") == (204, None)
        until(office, settled=False)
        for step in ("in-ordnung", "wieder"):
            assert office.says(f"{pc.path}/aufraeumen/gibt-es-nicht/{step}")[0] == 404
        assert office.client.get("/api/bueros/weg/mediathek/aufraeumen").status_code == 404
    # Das Büro sieht nur nach.
    after = {path: path.read_bytes() for path in pc.project.rglob("*") if path.is_file()}
    assert after == before


def test_what_became_fine_while_searching_does_not_come_back(pc: Pc) -> None:
    put(pc.project, "alt.png", data=picture())
    put(pc.project, "spiel.gd", data=b"pass")

    def meanwhile(file: File) -> None:
        if file.path == "spiel.gd":
            settle_it = Order().settle("unbenutzt:alt.png")
            pc.attachments.change(pc.id, lambda each: replace(each, media=settle_it))

    def nobody() -> dict[str, Any]:
        return {}

    pc.media.before_open = meanwhile
    showing = Showing(
        pc.browsing, pc.attachments, pc.offices.current, tuple, nobody, nobody, lambda: None
    )
    survey, order = asyncio.run(showing.survey(pc.id))
    assert [each.key for each in survey.findings] == list(order.settled) == ["unbenutzt:alt.png"]


def test_the_demo_has_something_of_each_kind_to_tidy_up() -> None:
    sources, clock = demo(standing_at=62)
    building = Building(with_demo_media(sources, clock), clock)
    with running(building) as (client, _, _):
        found = client.get("/api/bueros/mondhafen/mediathek/aufraeumen").json()
    assert (found["code"], found["vollstaendig"]) == (True, True)
    names = [(each["art"], each["name"]) for each in found["befunde"]]
    for wanted in (
        ("unbenutzt", "logo"),
        ("doppelt", "kiste"),
        ("gross", "kiste"),
        ("unvollstaendig", "antenne_color.png"),
        ("unvollstaendig", "funkspruch.wav"),
        ("ohne_herkunft", "ui_klick"),
    ):
        assert wanted in names
    unused = {name for kind, name in names if kind == "unbenutzt"}
    assert unused == {
        "logo",
        "hafen_bei_nacht",
        "rover_faehrt",
        "funkfeuer",
        "kran_hebt",
        "kuppel_dreht",
    }
    assert [name for kind, name in names if kind == "ohne_herkunft"] == ["ui_klick"]


def test_a_project_that_is_away_or_whose_git_is_broken(pc: Pc) -> None:
    (pc.project / ".git/HEAD").write_text("kaputt", encoding="utf-8")
    with pc.opened() as office:
        answer = pc.ask(office)
        assert (answer.status_code, "Git sagt gerade nicht" in answer.json()["detail"]) == (
            503,
            True,
        )
    pc.project.rename(pc.project.with_name("weg"))
    with pc.opened() as office:
        assert pc.ask(office).status_code == 409


@pytest.mark.parametrize("language", Language)
def test_the_demo_has_pictures_sounds_and_a_film(language: Language) -> None:
    sources, clock = demo(standing_at=62, language=language)
    building = Building(with_demo_media(sources, clock, language), clock)
    with running(building) as (client, _, _):
        path = "/api/bueros/mondhafen/mediathek"
        found = client.get(path).json()
        assert list(differences(example(LIST), found)) == []
        things = entries(found)
        assert {entry["art"] for entry in things.values()} == {"bild", "sprite", "klang", "film"}
        assert things["rover"]["geaendert"].startswith("2026-12-27T")
        looks = [client.get(f"{path}/eintraege/{entry['id']}").json() for entry in things.values()]
        titles = {look["commit"]["titel"] for look in looks}
        words = json.loads((MEDIA / "en.json").read_bytes())
        # Jeder Text hat einen englischen, und keiner bleibt übrig.
        german = {text for text in words if text != "Mondhafen"}
        english = {words[text] for text in german}
        # Auch die Titel früherer Fassungen und derer aus Branches.
        for entry in things.values():
            for file in ("", *(f"?datei={each['id']}" for each in entry["dateien"])):
                answer = client.get(f"{path}/eintraege/{entry['id']}/fassungen{file}")
                if answer.status_code == 200:
                    titles |= {each["titel"] for each in answer.json()["fassungen"]}
        titles |= {each["text"] for look in looks for each in look["frueher"] if each["text"]}
        assert titles == (german if language is Language.GERMAN else english)
        assert not german & english
        assert {look["commit"]["rolle"] for look in looks} == {
            Part.ART.named(language),
            None,
        }
        assert "CC0" in {look["lizenz"] for look in looks}
        for name, file in files(found).items():
            assert client.get(f"{path}/dateien/{file}").status_code == 200
            if name.endswith(".png"):
                assert client.get(f"{path}/dateien/{file}/vorschau").status_code == 200
        # Jedes Sprite lässt sich zusammensetzen, auch Bau und Arbeit.
        why: dict[str, Any] = {}
        for name, entry in things.items():
            if entry["art"] == "sprite":
                build = client.get(f"{path}/eintraege/{entry['id']}/aufbau").json()
                assert list(differences(example(BUILD), build)) == []
                why[name] = [build["grund"], *(sheet["grund"] for sheet in build["boegen"])]
                assert client.get(f"{path}/eintraege/{entry['id']}/vorschau").status_code == 200
                assert build["hinweis"] is None
        assert {name for name, reasons in why.items() if any(reasons)} == set()
        assert set(why) == {
            *("rover", "schlepper", "lotse", "landung"),
            *("kuppel_build", "kuppel_work"),
        }
        rover = f"{path}/eintraege/{things['rover']['id']}/fassungen"
        past = client.get(rover).json()["fassungen"]
        assert [each["branch"] for each in past] == [None, None, "grafik/rover-blau"]
        build = client.get(f"{rover}/{past[0]['id']}/aufbau").json()
        assert [sheet["grund"] for sheet in build["boegen"]] == [None] * 3
        [before] = [each for each in build["dateien"] if each["name"] == "body_color.png"]
        old = client.get(f"{path}/fassungen/{past[0]['id']}/dateien/{before['id']}")
        now = client.get(f"{path}/dateien/{before['id']}")
        assert (old.status_code, old.content == now.content) == (200, False)
        assert client.get(f"{path}?stand={found['stand']}").status_code == 204
        assert client.get("/api/bueros/vereinsseite/mediathek").json()["gruppen"] == []
        shelf = client.get(f"{path}/regal").json()
        assert [each["name"] for each in shelf["neueste"]] == ["hafen_bei_nacht", "rover", "kuppel"]
        says = {
            Language.GERMAN: "Der Explorer ließ sich hier nicht öffnen.",
            Language.ENGLISH: "Explorer could not be opened here.",
        }
        empty: Any = {"bilder": 0, "klaenge": 0, "filme": 0, "neueste": []}
        assert client.get("/api/bueros/vereinsseite/mediathek/regal").json() == empty
        rover = things["rover"]
        shown = Office(client, FakeMailboxes()).says(
            "bueros/mondhafen/mediathek/eintraege/" + rover["id"] + "/zeigen",
            datei=rover["dateien"][0]["id"],
        )
        assert shown == (503, {"detail": says[language]})


def test_the_demo_knows_files_without_a_commit(tmp_path: Path) -> None:
    put(tmp_path, "Hafen/a.png")
    media = DemoMedia("D:\\Projekte\\Hafen", lambda: NOON, tmp_path)
    [file] = media.find(Order()).files
    assert file.changed_ns == NOON.replace(hour=14).timestamp() * 1e9
    assert media.made([file]) == (None, True)
    with pytest.raises(FolderRefusedError):
        media.folder("E:\\Filme")
    with pytest.raises(GoneError):
        media.open(File("b.png", 1, 1), Order())
    versions = DemoVersions("D:\\Projekte\\Hafen", lambda: NOON, tmp_path, tmp_path / "frueher")
    assert versions.past(file, [file]) == Past()
    with pytest.raises(GoneError):
        versions.open("hafen-1", "b.png")


PAST = "/api/bueros/<id>/mediathek/eintraege/<id>/fassungen`"


def sheet(colour: str) -> bytes:
    """Ein Bogen mit zwei Bildern."""
    data = BytesIO()
    Image.new("RGBA", (8, 4), colour).save(data, "PNG")
    return data.getvalue()


def test_an_earlier_picture_and_a_newer_one_from_a_branch(pc: Pc) -> None:
    put(pc.project, "docs/grafik/UEBERGABE.md")
    pc.repo.commit("art/a.png", picture(8, 6), 0)
    pc.repo.commit("art/a.png", picture(9, 6), 1)
    pc.repo.git("switch", "--quiet", "--create", "grafik/breit")
    pc.repo.commit("art/a.png", picture(20, 6), 2)
    pc.repo.git("switch", "--quiet", "main")
    pc.world.people.answer = (person("p1", pc.id, name="Mira", role="Grafik"),)
    pc.world.teams.answer = {pc.id: Team(roles=(Role("Grafik", "grafik"),))}
    with pc.opened() as office:
        found = pc.list(office)
        entry, file = entries(found)["a"]["id"], files(found)["a.png"]
        path = f"/eintraege/{entry}/fassungen"
        past = pc.ask(office, f"{path}?datei={file}").json()
        assert list(differences(example(PAST), past)) == []
        first, newer = past["fassungen"]
        assert (first["branch"], first["person"], first["rolle"]) == (None, "p1", "Grafik")
        assert (newer["branch"], newer["titel"]) == ("grafik/breit", "art/a.png 2")

        def width(version: Any) -> int:
            answer = pc.ask(office, f"/fassungen/{version['id']}/dateien/{version['datei']}")
            assert (answer.status_code, answer.headers["content-type"]) == (200, "image/png")
            return Image.open(BytesIO(answer.content)).width

        assert (width(first), width(newer)) == (8, 20)
        # Der ganze Eintrag ist kein Sprite, und erraten lässt sich nichts.
        assert pc.ask(office, path).status_code == 404
        assert pc.ask(office, f"{path}?datei=fremd").status_code == 404
        assert pc.ask(office, "/eintraege/fremd/fassungen").status_code == 404
        assert pc.ask(office, f"{path}/{first['id']}/aufbau").status_code == 404
        for commit, name in ((pc.repo.head(), file), (first["id"], "docs/grafik/UEBERGABE.md")):
            assert pc.ask(office, f"/fassungen/{commit}/dateien/{name}").status_code == 404


def test_an_earlier_sprite_is_put_together_from_its_own_files(pc: Pc) -> None:
    def written(fps: int) -> bytes:
        walk = {"rows": 1, "cols": 2, "col_meaning": "frame", "fps": fps, "passes": ["color"]}
        return json.dumps({"cell_size": [4, 4], "sheets": {"walk": walk}}).encode()

    put(pc.project, f"{SPRITE}/rover.json", data=written(5))
    put(pc.project, f"{SPRITE}/zahlen.json", data=b"[1]")
    pc.repo.commit(f"{SPRITE}/walk_color.png", sheet("red"), 0)
    put(pc.project, f"{SPRITE}/rover.json", data=written(9))
    pc.repo.commit(f"{SPRITE}/walk_color.png", sheet("blue"), 1)
    with pc.opened() as office:
        entry = entries(pc.list(office))["rover"]["id"]
        [before] = pc.ask(office, f"/eintraege/{entry}/fassungen").json()["fassungen"]
        path = f"/eintraege/{entry}/fassungen/{before['id']}/aufbau"
        build = pc.ask(office, path).json()
        assert list(differences(example(BUILD), build)) == []
        [walk] = build["boegen"]
        assert (walk["grund"], walk["ablauf"]["fps"]) == (None, 5)
        [file] = build["dateien"]
        assert file["id"] == walk["ebenen"]["color"]
        answer = pc.ask(office, f"/fassungen/{before['id']}/dateien/{file['id']}")
        assert answer.content == sheet("red")
        # Die JSON gibt es dort, aber sie beschrieb noch nichts.
        put(pc.project, f"{SPRITE}/rover.json", data=b"{}")
        pc.repo.commit(f"{SPRITE}/a.txt", "x", 2)
        put(pc.project, f"{SPRITE}/rover.json", data=written(5))
        pc.repo.commit(f"{SPRITE}/a.txt", "y", 3)
        pc.list(office)
        broken, *_ = pc.ask(office, f"/eintraege/{entry}/fassungen").json()["fassungen"]
        path = f"/eintraege/{entry}/fassungen/{broken['id']}/aufbau"
        assert pc.ask(office, path).status_code == 404


def test_what_was_offered_long_ago_is_forgotten(pc: Pc, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(comparing, "MOST_OFFERED", 1)
    for minute in range(3):
        pc.repo.commit("a.png", picture(8 + minute), minute)
    with pc.opened() as office:
        found = pc.list(office)
        path = f"/eintraege/{entries(found)['a']['id']}/fassungen?datei={files(found)['a.png']}"
        status = [
            pc.ask(office, f"/fassungen/{each['id']}/dateien/{each['datei']}").status_code
            for each in pc.ask(office, path).json()["fassungen"]
        ]
        assert status == [404, 200]


def test_a_large_film_jumps_without_being_read_as_a_whole(pc: Pc) -> None:
    """Auch aus einem dazugenommenen Ordner außerhalb des Projekts."""
    size = 3_000_000_000
    put(pc.outside, "gross.mp4")
    with (pc.outside / "gross.mp4").open("r+b") as film:
        film.seek(size - 4)
        film.write(b"ende")
    read = 0

    class Counting(FileIO):
        def read(self, size: int | None = -1, /) -> bytes:
            nonlocal read
            data = super().read(size)
            read += len(data)
            return data

    with pc.opened() as office:
        assert office.says(f"{pc.path}/ordner", ordner=str(pc.outside))[0] == 204
        found = pc.until(office, lambda each: "gross" in entries(each))
        entry, file = entries(found)["gross"], files(found)["gross.mp4"]
        assert entry["art"] == "film"
        pc.media.open_with(lambda path: cast("BinaryIO", Counting(path)))
        answer = pc.ask(office, f"/dateien/{file}", Range=f"bytes={size - 4}-")
        assert (answer.status_code, answer.content) == (206, b"ende")
        assert answer.headers["content-range"] == f"bytes {size - 4}-{size - 1}/{size}"
        middle = pc.ask(office, f"/dateien/{file}", Range="bytes=1000000000-1000000009")
        assert (middle.status_code, middle.content) == (206, bytes(10))
        assert read == 14
        # Außerhalb des Repos kennt niemand frühere Fassungen.
        past = pc.ask(office, f"/eintraege/{entry['id']}/fassungen?datei={file}")
        assert past.json() == {"fassungen": []}


def test_an_earlier_film_comes_in_pieces_too(pc: Pc) -> None:
    pc.repo.commit("film.webm", bytes(range(256)) * 4000, 0)
    pc.repo.commit("film.webm", b"kurz", 1)
    with pc.opened() as office:
        found = pc.list(office)
        path = f"/eintraege/{entries(found)['film']['id']}/fassungen"
        [before] = pc.ask(office, f"{path}?datei={files(found)['film.webm']}").json()["fassungen"]
        path = f"/fassungen/{before['id']}/dateien/{before['datei']}"
        answer = pc.ask(office, path, Range="bytes=1000000-1000003")
        assert (answer.status_code, answer.headers["content-type"]) == (206, "video/webm")
        assert answer.content == bytes((64, 65, 66, 67))
        assert pc.ask(office, path, Range="bytes=2000000-").status_code == 416
