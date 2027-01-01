"""Die Ansicht „Sicherung“ über echtes HTTP, mit einer echten `board.db` und echten Ordnern."""

import asyncio
import json
import os
import subprocess
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any, cast

import httpx2
import pytest

from officorama.board.adapters.backup_folders import BackupFolders
from officorama.board.adapters.board_file import NAME, BoardFile
from officorama.board.adapters.board_paper import PLACE, BoardPaper
from officorama.board.application.board import Board
from officorama.board.application.copying import Copying
from officorama.board.application.counting import Counting
from officorama.board.application.roles import RoleList
from officorama.board.application.safekeeping import Safekeeping
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.backups import Occasion
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.roster import BoardRole
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.board_safety import BoardSafety
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.own_language import OwnLanguage
from officorama.buero.adapters.own_safety import OwnSafety
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.securing import Securing
from officorama.buero.domain.alarms import unsaved
from officorama.buero.domain.readings import Office
from officorama.buero.ports.safety import Guard
from officorama.shared.language import Language, Sentence, sentence
from officorama.shared.office import office_id
from tests.unit.boards import GAME, Clock, Desk
from tests.unit.language import german
from tests.unit.offices import NOON, FakeWorld
from tests.unit.proposing import proposing
from tests.unit.test_app import HEADERS, running
from tests.unit.test_board_web import Site
from tests.unit.test_wire import differences, example

LOOK = "/api/bueros/<id>/sicherungen`"
PREVIEW = "/api/bueros/<id>/sicherungen/<name>`"


class Pc:
    """Ein PC mit einem Projekt, dem eigenen Ordner des Programms und einem zweiten Laufwerk."""

    def __init__(self, folder: Path) -> None:
        self.home, self.project, self.drive = (folder / name for name in ("eigenes", "Hafen", "E"))
        self.project.mkdir()
        self.drive.mkdir()
        self.settings, self.folders = Settings(self.home), Folders()
        self.id = office_id(str(self.project))
        harbour = Office(self.id, "Hafen", str(self.project))
        self.settings.change_offices(lambda _: (harbour,))
        self.offices = AttachedOffices(self.settings, self.folders, proposing())
        self.offices.interval = 0.01
        self.store = BoardFile(self.home)
        self.desk = Desk(self.home, self.id)
        self.now = NOON
        language = OwnLanguage(self.settings, lambda: "de")
        safety = OwnSafety(self.settings, self.folders)
        vault = BackupFolders(self.home, safety.folder, os.path.isdir, lambda: self.now)
        self.guard = Guard(
            Safekeeping(self.store, vault, lambda: self.now),
            Copying(self.store, BoardPaper()),
            safety,
        )
        self.source = BoardSafety(self.guard, self.offices.current)
        self.language = language

    @contextmanager
    def opened(self) -> Generator[Site]:
        sources = replace(
            FakeWorld().sources(),
            offices=self.offices,
            boards=OfficeBoards(Counting(self.store), lambda: NOON),
            board=Board(self.store, Clock()),
            safety=self.source,
            guard=self.guard,
            language=self.language,
        )
        with running(Building(sources, lambda: NOON, Pace(publish=0.01))) as (client, _, _):
            yield Site(client, self.id)

    @property
    def paper(self) -> Path:
        return self.project / PLACE


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def choose(site: Site, folder: str | None) -> httpx2.Response:
    return site.client.post(
        "/api/sicherung/ordner",
        json={"ordner": folder},
        headers=HEADERS | {"X-Officorama-Kennzeichen": site.token},
    )


def looked(site: Site, copy: bool) -> Any:
    """Der Schalter stimmt gleich nach dem Speichern."""
    look = site.get("sicherungen")
    assert look["kopie"] is copy
    return look


def test_going_back_to_yesterday(pc: Pc) -> None:
    pc.desk.add("Kran")
    with pc.opened() as site:
        look = site.get("sicherungen")
        assert list(differences(example(LOOK), look)) == []
        [backup] = look["sicherungen"]
        assert (look["ordner"], look["gewaehlt"], look["selbes_laufwerk"], look["hinweis"]) == (
            str(pc.home / "sicherungen"),
            False,
            True,
            None,
        )
        assert look["zuletzt"] == backup["zeit"]

        pc.desk.add("Kai")
        path = f"sicherungen/{backup['name']}"
        preview = site.get(path)
        assert list(differences(example(PREVIEW), preview)) == []
        [change] = preview["aendert"]
        assert (change["nummer"], change["was"], change["art"]) == (2, "wird_ausgeblendet", "karte")
        assert preview["bueros"] is None

        pc.desk.add("Mole")
        body = {"aenderung": preview["aenderung"]}
        late = site.post(f"{path}/wiederherstellen", body)
        assert late.status_code == 409
        assert "eben noch etwas geändert" in late.json()["detail"]
        body = {"aenderung": site.get(path)["aenderung"]}
        assert site.post(f"{path}/wiederherstellen", body).status_code == 204
        assert [card["titel"] for card in site.get("board")["karten"]] == ["Kran"]
        assert {each["anlass"] for each in site.get("sicherungen")["sicherungen"]} == {
            "taeglich",
            "wiederherstellen",
        }
        assert site.post(f"{path}/wiederherstellen", body).status_code == 409


def test_what_there_is_not(pc: Pc) -> None:
    pc.desk.add()
    with pc.opened() as site:
        for name in ("2026-01-01-120000-taeglich", "board"):
            answer = site.client.get(f"/api/bueros/{pc.id}/sicherungen/{name}")
            assert (answer.status_code, answer.json()["detail"]) == (
                404,
                "Diese Sicherung gibt es nicht mehr.",
            )
        elsewhere = Site(site.client, "fremd")
        for path in ("sicherungen", "sicherungen/x", "board/kopie?art=md"):
            answer = site.client.get(f"/api/bueros/fremd/{path}")
            assert (answer.status_code, answer.json()["detail"]) == (
                404,
                "Dieses Büro gibt es nicht.",
            )
        assert elsewhere.post("kopie", {"an": True}).status_code == 404
        assert elsewhere.post("sicherungen/x/wiederherstellen", {"aenderung": 1}).status_code == 404


def test_going_back_makes_an_entry_valid_again(pc: Pc) -> None:
    pc.desk.add("Kran")
    know = pc.desk.board.knowledge
    number = know.note(pc.desk.office, InsightDraft(Kind.TECHNIQUE, "Drehen"), GAME)
    pc.guard.keeping.save(Occasion.DAILY)
    know.outdate(pc.desk.office, number, USER)
    later = know.note(pc.desk.office, InsightDraft(Kind.TECHNIQUE, "Neu"), GAME)
    with pc.opened() as site:
        [backup] = site.get("sicherungen")["sicherungen"]
        path = f"sicherungen/{backup['name']}"
        preview = site.get(path)
        changes = [
            (each["nummer"], each["art"], each["was"], each["worin"]) for each in preview["aendert"]
        ]
        assert changes == [
            (number, "wissen", "aendert_sich", ["gueltigkeit"]),
            (later, "wissen", "wird_ausgeblendet", []),
        ]
        answer = site.post(f"{path}/wiederherstellen", {"aenderung": preview["aenderung"]})
        assert answer.status_code == 204
        assert [each["ueberholt"] for each in site.get("board")["wissen"]] == [False]


def test_a_damaged_board_comes_back_with_every_office(pc: Pc) -> None:
    pc.desk.add("Kran")
    pc.desk.board.knowledge.note(pc.desk.office, InsightDraft(Kind.TECHNIQUE, "Drehen"), GAME)
    pc.desk.board.hand_over(pc.desk.office, None, "Hält.", GAME)
    Desk(pc.home, "geschlossen").add("Alt")
    pc.guard.keeping.save(Occasion.DAILY)
    (pc.home / NAME).write_bytes(b"kaputt " * 1000)
    with pc.opened() as site:
        look = site.get("sicherungen")
        # Die von heute ist da. Dass die Datei kaputt ist, sagt die Quelle „Board“.
        assert look["hinweis"] is None
        path = f"sicherungen/{look['sicherungen'][0]['name']}"
        preview = site.get(path)
        assert (preview["aenderung"], preview["aendert"]) == (None, [])
        assert {
            (each["name"], each["karten"], each["fragen"], each["wissen"], each["uebergaben"])
            for each in preview["bueros"]
        } == {("Hafen", 1, 0, 1, 1), (None, 1, 0, 0, 0)}
        answer = site.post(f"{path}/wiederherstellen", {"aenderung": None})
        assert answer.status_code == 204
        assert [card["titel"] for card in site.get("board")["karten"]] == ["Kran"]
        assert site.get("sicherungen")["hinweis"] is None


def test_the_folder_for_the_backups(pc: Pc) -> None:
    pc.desk.add()
    with pc.opened() as site:
        site.get("sicherungen")
        pc.now += timedelta(minutes=1)
        assert choose(site, f' "{pc.drive}" ').status_code == 204
        look = site.get("sicherungen")
        assert (look["ordner"], look["gewaehlt"], look["hinweis"]) == (str(pc.drive), True, None)
        assert [each["beiseite"] for each in look["sicherungen"]] == [False, True]
        assert len(list(pc.drive.iterdir())) == 1  # Gleich, nicht erst morgen.
        for folder, words in (
            ("Sicherungen", "kein ganzer Pfad"),
            (pc.drive / "x", "gibt es nicht"),
        ):
            answer = choose(site, str(folder))
            assert (answer.status_code, words in answer.json()["detail"]) == (422, True)
        assert site.get("sicherungen")["ordner"] == str(pc.drive)
        assert Settings(pc.home).backup_folder() == str(pc.drive)
        assert choose(site, None).status_code == 204
        assert site.get("sicherungen")["gewaehlt"] is False
        assert Settings(pc.home).backup_folder() is None

        (pc.home / "einstellungen.json").write_text("{", encoding="utf-8")
        answer = choose(site, str(pc.drive))
        assert (answer.status_code, answer.json()["detail"]) == (
            503,
            "Das ließ sich gerade nicht speichern.",
        )


def test_broken_settings_do_not_move_the_backups(pc: Pc) -> None:
    safety = OwnSafety(pc.settings, pc.folders)
    safety.choose_folder(str(pc.drive))
    assert safety.folder() == str(pc.drive)
    (pc.home / "einstellungen.json").write_text("{", encoding="utf-8")
    assert safety.folder() == str(pc.drive)


def test_the_copy_in_the_project(pc: Pc) -> None:
    pc.desk.add("Kran")
    with pc.opened() as site:
        assert not pc.paper.exists()  # Aus ist voreingestellt.
        assert site.post("kopie", {"an": True}).status_code == 204
        assert "Kran" in pc.paper.read_text(encoding="utf-8")
        look = looked(site, copy=True)
        assert look["kopie_hinweis"] is None
        pc.desk.add("Kai")
        site.get("sicherungen")
        assert "Kai" in pc.paper.read_text(encoding="utf-8")

        assert site.post("kopie", {"an": False}).status_code == 204
        looked(site, copy=False)
        before = pc.paper.read_bytes()  # Sie bleibt liegen,
        pc.desk.add("Mole")
        site.get("sicherungen")
        assert pc.paper.read_bytes() == before  # und niemand schreibt mehr hinein.


def test_the_switch_is_right_before_the_offices_are_read_again(pc: Pc) -> None:
    pc.desk.add("Kran")
    before = pc.settings.offices()
    securing = Securing(pc.guard, lambda: before, lambda: None)

    def switch() -> bool:
        return asyncio.run(securing.look(pc.id)).copy

    asyncio.run(securing.want_copy(pc.id, wanted=True))
    assert switch()
    asyncio.run(securing.want_copy(pc.id, wanted=False))
    assert not switch()
    pc.paper.unlink()
    assert not switch()
    assert not pc.paper.exists()  # Auch dann schreibt niemand mehr hinein.
    # Ist die Datei gerade kaputt, gilt, was zuletzt gelesen wurde.
    before = tuple(replace(each, copy=True) for each in before)
    (pc.home / "einstellungen.json").write_text("{", encoding="utf-8")
    assert switch()


def test_a_foreign_file_keeps_the_switch_off(pc: Pc) -> None:
    pc.desk.add()
    pc.paper.parent.mkdir(parents=True)
    pc.paper.write_text("# Unser Board\n", encoding="utf-8")
    with pc.opened() as site:
        answer = site.post("kopie", {"an": True})
        assert (answer.status_code, "stammt nicht vom Büro" in answer.json()["detail"]) == (
            503,
            True,
        )
        assert site.get("sicherungen")["kopie"] is False
    assert pc.paper.read_text(encoding="utf-8") == "# Unser Board\n"


def test_somebody_edits_the_copy_later(pc: Pc) -> None:
    pc.desk.add()
    with pc.opened() as site:
        assert site.post("kopie", {"an": True}).status_code == 204
        looked(site, copy=True)
        pc.paper.write_text(pc.paper.read_text(encoding="utf-8") + "Meins\n", encoding="utf-8")
        pc.desk.add("Kai")
        assert "von Hand geändert" in site.get("sicherungen")["kopie_hinweis"]
        assert "Meins" in pc.paper.read_text(encoding="utf-8")
        assert "Kai" not in pc.paper.read_text(encoding="utf-8")
    reading = pc.source.read()
    assert reading.value.copied == frozenset()
    assert reading.hint
    pc.paper.unlink()
    assert pc.source.read().hint is None
    assert pc.source.read().value.copied == {pc.id}


def test_a_project_that_is_away(pc: Pc) -> None:
    pc.desk.add()
    pc.project.rename(pc.project.with_name("weg"))
    pc.offices.read()
    with pc.opened() as site:
        answer = site.post("kopie", {"an": True})
        assert (answer.status_code, answer.json()["detail"]) == (
            409,
            "Der Ordner dieses Büros ist gerade nicht da.",
        )
    pc.settings.change_offices(lambda offices: tuple(replace(each, copy=True) for each in offices))
    pc.offices.read()
    assert pc.source.read().value.copied == frozenset()
    assert not pc.project.exists()


def test_a_damaged_board_and_a_copy_the_user_wants(pc: Pc) -> None:
    pc.desk.add()
    with pc.opened() as site:
        site.post("kopie", {"an": True})
        looked(site, copy=True)
        (pc.home / NAME).write_bytes(b"kaputt " * 1000)
        look = site.get("sicherungen")
        assert (look["kopie"], look["kopie_hinweis"]) == (True, None)
    pc.offices.read()
    before = pc.paper.read_bytes()
    # Die von heute ist da. Dass die Datei kaputt ist, sagt die Quelle „Board“.
    assert pc.source.read().hint is None
    pc.now += timedelta(days=4)
    again = BoardSafety(
        replace(pc.guard, keeping=Safekeeping(pc.store, pc.guard.keeping.vault, lambda: pc.now)),
        pc.offices.current,
    )
    for source in (pc.source, again):  # Auch nach einem Neustart.
        reading = source.read()
        assert source.latest() == reading.value
        assert reading.value.problem == reading.hint
        assert reading.value.copied == frozenset()
        [alert] = unsaved(source.latest(), pc.now)
        assert isinstance(alert.text, Sentence)
        assert "4 Tage alt" in german(alert.text)
    assert pc.paper.read_bytes() == before


def without_media(item: Any) -> Any:
    if isinstance(item, list):
        return [without_media(each) for each in cast("list[Any]", item)]
    if isinstance(item, dict):
        rows = cast("dict[str, Any]", item).items()
        return {key: without_media(value) for key, value in rows if key != "medien"}
    return item


def test_to_take_away(pc: Pc) -> None:
    pc.settings.change_offices(
        lambda offices: tuple(replace(each, name="Häfen & Co.") for each in offices)
    )
    number = pc.desk.add("Kran")
    hidden = pc.desk.add("Weg")
    pc.desk.board.hide_card(pc.id, hidden, pc.desk.detail(hidden).entries[0].who)
    pc.desk.ask(number)
    with pc.opened() as site:
        path = f"/api/bueros/{pc.id}/board/kopie"
        text = site.client.get(path, params={"art": "md"})
        assert text.headers["content-type"] == "text/markdown; charset=utf-8"
        assert text.headers["content-disposition"] == (
            "attachment; filename*=UTF-8''H%C3%A4fen%20%26%20Co..md"
        )
        assert text.text.startswith("# Board von Häfen & Co.\n")
        assert "Weg" not in text.text
        everything = site.client.get(path, params={"art": "json"}).json()
        assert everything["buero"] == "Häfen & Co."
        # Was darin zu sehen ist, weiß nur das laufende Büro. In der Kopie stehen die Pfade.
        cards = [without_media(site.get(f"karten/{nr}")) for nr in (number, hidden)]
        assert everything["karten"] == cards
        assert [each["nummer"] for each in everything["fragen"]] == [3]
        site.speak("en")
        assert site.client.get(path, params={"art": "md"}).text.startswith("# Board of Häfen")
        assert site.client.get(path, params={"art": "pdf"}).status_code == 422


def test_the_office_never_commits(pc: Pc) -> None:
    git = ["git", "-C", str(pc.project), "-c", "user.name=T", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    pc.desk.add()
    with pc.opened() as site:
        assert site.post("kopie", {"an": True}).status_code == 204
    counted = subprocess.run(
        [*git, "rev-list", "--count", "HEAD"], check=True, capture_output=True, text=True
    )
    listed = subprocess.run(
        [*git, "status", "--porcelain"], check=True, capture_output=True, text=True
    )
    assert (counted.stdout.strip(), listed.stdout.strip()) == ("1", "?? docs/")


def test_it_survives_a_restart(pc: Pc) -> None:
    pc.desk.add()
    with pc.opened() as site:
        site.post("kopie", {"an": True})
        choose(site, str(pc.drive))
    kept = json.loads((pc.home / "einstellungen.json").read_text(encoding="utf-8"))
    assert kept["sicherungen"] == str(pc.drive)
    assert [each["kopie_ins_projekt"] for each in kept["bueros"]] == [True]
    [office] = Settings(pc.home).offices()
    assert office.copy
    pc.settings.change_offices(lambda offices: tuple(replace(each, copy=False) for each in offices))
    assert Settings(pc.home).backup_folder() == str(pc.drive)  # Eins stört das andere nicht.


def test_the_language_of_what_nobody_asked_for(tmp_path: Path) -> None:

    language = OwnLanguage(Settings(tmp_path), lambda: "en_GB")
    assert language.say(sentence("copy.hint")) == "generated, do not edit"
    language.remember(Language.GERMAN)
    assert language.say(sentence("copy.hint")) == "wird erzeugt, nicht bearbeiten"


def test_the_demo_has_backups_that_look_like_the_example() -> None:
    with running(Building(*demo(standing_at=62), Pace(publish=0.01))) as (client, _, _):
        site = Site(client, "mondhafen")
        look = site.get("sicherungen")
        assert list(differences(example(LOOK), look)) == []
        assert [each["anlass"] for each in look["sicherungen"]] == [
            "taeglich",
            "taeglich",
            "taeglich",
            "taeglich",
            "aufbau",
        ]
        wanted = example(PREVIEW)
        fates = set[str]()
        for backup in look["sicherungen"]:
            preview = site.get(f"sicherungen/{backup['name']}")
            assert list(differences(wanted, preview)) == []
            fates |= {change["was"] for change in preview["aendert"]}
        assert fates == {"aendert_sich", "wird_ausgeblendet"}
        # Hin und zurück.
        before = [card["titel"] for card in site.get("board")["karten"]]
        path = f"sicherungen/{look['sicherungen'][2]['name']}"
        body = {"aenderung": site.get(path)["aenderung"]}
        assert site.post(f"{path}/wiederherstellen", body).status_code == 204
        titles = {card["titel"] for card in site.get("board")["karten"]}
        assert "Ein Leuchtturm" in titles
        [newest, *_] = site.get("sicherungen")["sicherungen"]
        assert newest["anlass"] == "wiederherstellen"
        path = f"sicherungen/{newest['name']}"
        body = {"aenderung": site.get(path)["aenderung"]}
        assert site.post(f"{path}/wiederherstellen", body).status_code == 204
        assert [card["titel"] for card in site.get("board")["karten"]] == before

        assert choose(site, "Sicherungen").status_code == 422
        assert choose(site, "E:\\Sicherungen").status_code == 204
        look = site.get("sicherungen")
        assert (look["selbes_laufwerk"], look["ordner"]) == (False, "E:\\Sicherungen")
        assert site.post("kopie", {"an": True}).status_code == 204
        looked(site, copy=True)


def test_the_demo_keeps_thirty_days_and_loses_nothing() -> None:
    now = [62.0]
    sources, _ = demo(clock=lambda: now[0])
    assert sources.guard
    assert sources.board
    keeping = sources.guard.keeping
    keeping.attend()
    before = sources.board.look("mondhafen").contents
    names = {backup.name for backup in keeping.kept()}
    today = keeping.kept()[0]
    sources.board.comment("mondhafen", 21, "Neu", Actor("p", "P", "Leitung"))
    now[0] += 180 * 31  # Jeder Tag der Vorführung dauert drei Minuten.
    keeping.attend()
    assert len(names & {backup.name for backup in keeping.kept()}) == 0
    keeping.vault.keep(today)
    sources.board.hide_card("mondhafen", 21, USER)
    keeping.vault.put_back(today)
    assert sources.board.look("mondhafen").contents == before
    # Was vorher daran geändert wird, gilt am Board, die Sicherung selbst bleibt, wie sie war.
    roster = (BoardRole("Leitung"),)
    keeping.vault.put_back(today, lambda store: RoleList(store, lambda: NOON).keep("neu", roster))
    assert sources.board.roles.look("neu").roster == roster
    keeping.vault.put_back(today)
    assert sources.board.roles.look("neu").roster == ()
