"""Genannte Bilder, Filme und Klänge über echtes HTTP (docs/adr/0067-dateien-am-board.md)."""

import os
import shutil
from collections.abc import Generator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest

from officorama.__main__ import with_demo_media
from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building
from officorama.buero.ports.sources import Sources
from officorama.mediathek.adapters.demo_media import IGNORED, DemoMedia
from officorama.mediathek.domain.refusals import FolderRefusedError
from officorama.shared.language import Language
from tests.unit.boards import GAME, Clock, Desk
from tests.unit.boards import NOON as CLOCK
from tests.unit.media import picture, put, sound
from tests.unit.offices import NOON, FakeWorld
from tests.unit.test_app import Office, running
from tests.unit.test_media_web import Pc
from tests.unit.test_wire import differences, example

FILM = "art/output/_arbeit/kranhaus probe 2.webp"
BOARD = "/api/bueros/<id>/genannt/<datei>/stand`"
MENTIONS = "/api/bueros/<id>/mediathek/eintraege/<id>/genannt`"
BEFORE = CLOCK.timestamp() - 3600


class World(FakeWorld):
    def __init__(self, store: BoardFile, clock: Clock) -> None:
        super().__init__()
        self.store = store
        self.clock = clock

    def sources(self) -> Sources:
        return replace(
            super().sources(),
            boards=OfficeBoards(Counting(self.store), lambda: NOON),
            board=Board(self.store, self.clock),
        )


class Harbour(Pc):
    """Ein Projekt mit Board, dessen Ordner `_arbeit` Git ignoriert."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        put(self.project, FILM, "assets/kran.png", data=picture(20, 10))
        put(self.project, "assets/tor.wav", data=sound(0.5))
        put(self.project, ".gitignore", data=b"_arbeit/\n")
        put(self.project, "plan.txt", ".env", "logo.svg", data=b"geheim")
        put(folder, "geheim.png", data=picture())
        for path in (FILM, "assets/kran.png", "assets/tor.wav", "logo.svg"):
            os.utime(self.project / path, (BEFORE, BEFORE))
        store = BoardFile(folder / "eigenes")
        self.desk = Desk(folder / "eigenes", self.id)
        # Karten und Fragen kommen aus derselben Datei, in die auch eine Sitzung schreibt.
        self.world = World(store, self.desk.clock)

    def ask_about(self, text: str, *files: str, card: int | None = None) -> int:
        return self.desk.board.ask(
            self.id, QuestionDraft("Gut so?", ("Ja", "Nein"), "Ja", text, card, files=files), GAME
        )

    def write(self, text: str, column: Column = Column.NEXT) -> int:
        return self.desk.board.create(self.id, Draft(Texts("Kranhaus", text), column), USER)


@pytest.fixture
def harbour(own_settings: Path) -> Harbour:
    return Harbour(own_settings)


@pytest.fixture
def office(harbour: Harbour) -> Generator[Office]:
    with harbour.opened() as office:
        yield office


def got(harbour: Harbour, office: Office, path: str) -> httpx2.Response:
    return office.client.get(f"/api/bueros/{harbour.id}/{path}")


def asked(harbour: Harbour, office: Office, number: int) -> list[Any]:
    [question] = [
        each for each in got(harbour, office, "board").json()["fragen"] if each["nummer"] == number
    ]
    return question["medien"]


def test_a_question_shows_what_git_ignores_and_hands_it_out(
    harbour: Harbour, office: Office
) -> None:
    whole = str(harbour.project / FILM)
    [film] = asked(harbour, office, harbour.ask_about(f"Sieh dir {whole} an."))
    assert (film["name"], film["art"]) == ("kranhaus probe 2.webp", "bild")
    assert (film["geschrieben"], film["neuer"], film["fehlt"]) == ([whole], False, False)
    content = got(harbour, office, f"genannt/{film['id']}")
    assert content.content == (harbour.project / FILM).read_bytes()
    assert content.headers["content-type"] == "image/webp"
    part = office.client.get(
        f"/api/bueros/{harbour.id}/genannt/{film['id']}", headers={"Range": "bytes=0-3"}
    )
    assert (part.status_code, len(part.content)) == (206, 4)
    for _ in range(2):  # Einmal gezeichnet, einmal gemerkt.
        preview = got(harbour, office, f"genannt/{film['id']}/vorschau")
        assert (preview.status_code, preview.headers["content-type"]) == (200, "image/webp")


def test_nothing_but_media_of_the_project_ever_leaves(harbour: Harbour, office: Office) -> None:
    outside = harbour.project.parent / "geheim.png"
    link = harbour.project / "assets" / "verknuepft.png"
    link.symlink_to(outside)
    text = f"../geheim.png {outside} assets/verknuepft.png plan.txt .env \\\\server\\x\\a.png"
    assert asked(harbour, office, harbour.ask_about(text)) == []
    for name in ("fremd", "..%2Fgeheim.png", "assets%2Fkran.png"):
        for more in ("", "/vorschau", "/stand"):
            assert got(harbour, office, f"genannt/{name}{more}").status_code == 404


def test_a_file_swapped_for_a_link_later_stays_inside(harbour: Harbour, office: Office) -> None:
    [crane] = asked(harbour, office, harbour.ask_about("assets/kran.png"))
    path = harbour.project / "assets/kran.png"
    path.unlink()
    path.symlink_to(harbour.project.parent / "geheim.png")
    assert got(harbour, office, f"genannt/{crane['id']}").status_code == 404


def test_the_tile_says_that_a_file_changed_or_is_gone(harbour: Harbour, office: Office) -> None:
    number = harbour.ask_about("Davor assets/kran.png, danach", FILM)
    later = CLOCK.timestamp() + 86400
    os.utime(harbour.project / FILM, (later, later))
    film, crane = asked(harbour, office, number)
    assert [(each["neuer"], each["fehlt"]) for each in (film, crane)] == [
        (True, False),
        (False, False),
    ]
    (harbour.project / FILM).unlink()
    (harbour.project / "assets/kran.png").unlink()
    film, crane = asked(harbour, office, number)
    assert [(each["neuer"], each["fehlt"]) for each in (film, crane)] == [(False, True)] * 2
    assert got(harbour, office, f"genannt/{film['id']}/stand").status_code == 404


def test_a_card_says_it_since_its_texts_last_changed(harbour: Harbour, office: Office) -> None:
    def newer() -> bool:
        [crane] = got(harbour, office, f"karten/{card}").json()["medien"]
        return crane["neuer"]

    def edit(**texts: object) -> None:
        version = harbour.desk.board.card(harbour.id, card).card.version
        path = f"bueros/{harbour.id}/karten/{card}"
        assert office.says(path, fassung=version, **texts)[0] == 200

    card = harbour.write("So: assets/kran.png")
    assert not newer()
    later = harbour.desk.clock.now.timestamp() + 60
    os.utime(harbour.project / "assets/kran.png", (later, later))
    assert newer()
    harbour.desk.clock.now += timedelta(hours=1)
    # Ein neuer Titel und ein Kommentar sagen nichts über das Bild.
    edit(titel="Kranhaus 2")
    harbour.desk.board.comment(harbour.id, card, "Schön", GAME)
    assert newer()
    edit(beschreibung="Doch lieber so: assets/kran.png")
    assert not newer()


def test_the_answer_to_an_idea_is_the_same_card(harbour: Harbour, office: Office) -> None:
    number = harbour.write("So: assets/kran.png", Column.IDEAS)
    path = f"bueros/{harbour.id}/karten/{number}/idee"
    said = office.says(path, entscheidung="spaeter")
    card = got(harbour, office, f"karten/{number}").json()
    assert said == (200, {"karte": card, "leitung": None})
    assert [each["name"] for each in card["medien"]] == ["kran.png"]


def test_every_text_of_a_card_has_its_own(harbour: Harbour, office: Office) -> None:
    card = harbour.write("So: assets/kran.png")
    harbour.desk.board.comment(harbour.id, card, "Hör assets/tor.wav", GAME)
    harbour.ask_about("Sieh logo.svg", card=card)
    detail = got(harbour, office, f"karten/{card}").json()
    assert [each["name"] for each in detail["medien"]] == ["kran.png"]
    [comment] = detail["kommentare"]
    [question] = detail["fragen"]
    assert [each["name"] for each in (*comment["medien"], *question["medien"])] == [
        "tor.wav",
        "logo.svg",
    ]
    # Von einer Zeichnung gibt es kein Vorschaubild, sie ist selbst klein.
    drawing = question["medien"][0]["id"]
    assert got(harbour, office, f"genannt/{drawing}/vorschau").status_code == 422


def test_what_a_card_came_back_with_is_in_its_history(harbour: Harbour, office: Office) -> None:
    board, card = harbour.desk.board, harbour.desk.in_column(Column.RUNNING)
    board.give_back(harbour.id, card, GAME, files=("assets/kran.png",))
    board.take(harbour.id, card, GAME)
    board.submit(harbour.id, card, GAME)
    board.reopen(harbour.id, card, USER, f"Falsch, siehe {FILM}")
    history = got(harbour, office, f"karten/{card}").json()["verlauf"]
    shown = {each["was"]: [one["name"] for one in each["medien"]] for each in history}
    assert shown["zurueckgegeben"] == ["kran.png"]
    assert shown["wieder_offen"] == ["kranhaus probe 2.webp"]
    assert shown["zum_pruefen"] == []


def test_from_the_tile_to_the_library(harbour: Harbour, office: Office) -> None:
    film, crane = asked(harbour, office, harbour.ask_about("assets/kran.png", FILM))
    known = got(harbour, office, f"genannt/{crane['id']}/stand").json()
    assert list(differences(example(BOARD), known)) == []
    assert known["aufnehmen"] is False
    details = got(harbour, office, f"mediathek/eintraege/{known['eintrag']}").json()
    assert details["dateien"][0]["pfad"] == "assets/kran.png"
    before = got(harbour, office, f"genannt/{film['id']}/stand").json()
    assert (before["eintrag"], before["aufnehmen"]) == (None, True)
    # Ohne das Kennzeichen der eigenen Seite geht es nicht.
    path = f"bueros/{harbour.id}/genannt/{film['id']}/aufnehmen"
    assert office.client.post(f"/api/{path}", json={}).status_code == 403
    for _ in range(2):  # Ein zweiter Klick ändert nichts.
        status, _answer = office.says(path)
        assert status == 200
    harbour.until(office, lambda found: "kranhaus probe 2" in str(found))
    after = got(harbour, office, f"genannt/{film['id']}/stand").json()
    assert (after["eintrag"] is not None, after["aufnehmen"]) == (True, False)


def test_a_file_at_the_top_has_no_folder_to_join(harbour: Harbour, office: Office) -> None:
    put(harbour.project, ".gitignore", data=b"_arbeit/\nlogo.svg\n")
    [drawing] = asked(harbour, office, harbour.ask_about("logo.svg"))
    path = f"bueros/{harbour.id}/genannt/{drawing['id']}/aufnehmen"
    assert office.says(path)[0] == 422


def test_an_entry_names_the_cards_and_questions_it_is_in(harbour: Harbour, office: Office) -> None:
    harbour.write("Nichts zu sehen, auch nicht fremd/kran.png")
    card = harbour.write("So: assets/kran.png")
    handed = harbour.desk.in_column(Column.RUNNING)
    harbour.desk.board.comment(harbour.id, handed, "fertig", GAME, files=("assets/kran.png",))
    hidden = harbour.write("assets/kran.png", Column.IDEAS)
    harbour.desk.board.hide_card(harbour.id, hidden, USER)
    number = harbour.ask_about("Ist assets/kran.png gut?", card=card)
    [crane] = asked(harbour, office, number)
    entry = got(harbour, office, f"genannt/{crane['id']}/stand").json()["eintrag"]
    found = got(harbour, office, f"mediathek/eintraege/{entry}/genannt").json()
    assert list(differences(example(MENTIONS), found)) == []
    assert [each["nummer"] for each in found["karten"]] == [card, handed]
    assert found["fragen"] == [{"nummer": number, "frage": "Gut so?", "karte": card}]
    assert got(harbour, office, "mediathek/eintraege/fremd/genannt").status_code == 404


def test_without_its_folder_the_board_still_shows_its_texts(
    harbour: Harbour, office: Office
) -> None:
    number = harbour.ask_about("assets/kran.png")
    [crane] = asked(harbour, office, number)
    shutil.rmtree(harbour.project)
    [lost] = asked(harbour, office, number)
    assert (lost["id"], lost["fehlt"]) == (crane["id"], True)
    assert got(harbour, office, f"genannt/{crane['id']}").status_code == 404


@pytest.mark.parametrize("language", Language)
def test_the_demo_shows_a_film_git_ignores(language: Language) -> None:
    sources, clock = demo(standing_at=62, language=language)
    building = Building(with_demo_media(sources, clock, language), clock)
    with running(building) as (client, _, _):
        path = "/api/bueros/mondhafen"
        questions = client.get(f"{path}/board").json()["fragen"]
        [film] = [each for question in questions for each in question["medien"]]
        assert (film["name"], film["neuer"]) == ("möwen-probe 2.webp", False)
        standing = client.get(f"{path}/genannt/{film['id']}/stand").json()
        assert (standing["eintrag"], standing["aufnehmen"]) == (None, True)
        card = client.get(f"{path}/karten/13").json()
        assert [each["art"] for each in card["medien"]] == ["bild", "bild", "klang"]
        assert building.exhibiting
        assert building.exhibiting.look("fremd") is None


def test_the_demo_takes_no_other_folder() -> None:
    media = DemoMedia("D:\\Projekte\\Mondhafen", lambda: NOON)
    assert media.folder(IGNORED) == IGNORED
    with pytest.raises(FolderRefusedError):
        media.folder("assets")
