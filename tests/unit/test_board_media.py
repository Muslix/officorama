"""Bilder, Filme und Klänge, die eine Sitzung ausdrücklich an eine Frage oder Meldung hängt."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import NAME, STEPS
from officorama.board.adapters.mcp_call import desk_of
from officorama.board.adapters.office_media import SETTINGS, OfficeMedia
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column
from officorama.board.domain.history import What
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.shared.language import Language, speaking
from officorama.shared.office import office_id
from tests.unit.boards import GAME, Desk
from tests.unit.media import put

FILM = "art/kräne/kran hoch.webp"


class Hall:
    """Ein Projekt mit einem Ordner daneben, den der Nutzer dazunahm."""

    def __init__(self, folder: Path) -> None:
        self.project, self.beside, self.own = (folder / each for each in ("hafen", "neben", "own"))
        self.own.mkdir()
        put(self.project, FILM, "plan.txt", *(f"b{number}.png" for number in range(12)))
        put(self.beside, "ton.wav")
        put(folder, "geheim.png")
        self.office = office_id(str(self.project))
        self.desk = Desk(self.own, self.office)
        self.settle({"mediathek": {"dazu": [str(self.beside).replace("/", "\\"), 7, ""]}})
        self.tools = ToolDesk(
            self.desk.board,
            self.office,
            GAME,
            speaking(Language.GERMAN),
            self.desk.clock,
            media=self.media,
        )

    @property
    def media(self) -> OfficeMedia:
        return OfficeMedia(self.own, self.office)

    def settle(self, more: dict[str, object]) -> None:
        rows = [{"ordner": "/anderswo"}, "Unsinn", {"ordner": str(self.project)} | more]
        text = json.dumps({"bueros": rows}, ensure_ascii=False)
        (self.own / SETTINGS).write_text(text, encoding="utf-8-sig")


@pytest.fixture
def hall(tmp_path: Path) -> Hall:
    return Hall(tmp_path)


def refused(hall: Hall, written: str) -> Reason:
    with pytest.raises(RefusedError) as caught:
        hall.media(written)
    assert ("file", written) in caught.value.sentence.values
    return caught.value.reason


@pytest.mark.skipif(os.name == "nt", reason="Der ganze Pfad beginnt dort mit einem Laufwerk")
def test_a_file_is_noted_as_seen_from_the_project(hall: Hall) -> None:
    for written in (FILM, f" {hall.project}/{FILM} ", FILM.replace("/", "\\")):
        assert hall.media(written) == FILM
    assert hall.media(f"{hall.beside}/ton.wav") == f"{hall.beside}/ton.wav"


def test_what_the_user_could_not_see_is_refused_by_name(hall: Hall, tmp_path: Path) -> None:
    assert refused(hall, "weg.png") is Reason.FILE_MISSING
    assert refused(hall, "kran\0.png") is Reason.FILE_OUTSIDE
    assert refused(hall, "kran \ud83d.png") is Reason.FILE_MISSING
    assert refused(hall, "plan.txt") is Reason.FILE_NO_MEDIUM
    assert refused(hall, "../geheim.png") is Reason.FILE_OUTSIDE
    assert refused(hall, r"\\server\x\a.png") is Reason.FILE_OUTSIDE
    if os.name != "nt":
        (hall.project / "link.png").symlink_to(tmp_path / "geheim.png")
        assert refused(hall, "link.png") is Reason.FILE_MISSING
    (hall.own / SETTINGS).write_text("[]", encoding="utf-8")
    assert refused(hall, FILM) is Reason.FILES_UNKNOWN


def test_a_file_that_cannot_be_looked_up_counts_as_missing(
    hall: Hall, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_: object) -> str:
        raise OSError

    monkeypatch.setattr(os.path, "realpath", broken)
    assert refused(hall, FILM) is Reason.FILE_MISSING


def ask(hall: Hall, *files: str) -> str:
    from officorama.board.domain.rules import QuestionDraft

    return hall.tools.ask(QuestionDraft("Gut so?", ("Ja", "Nein"), "Ja", files=files))


def test_a_question_and_every_note_carry_their_files(hall: Hall) -> None:
    number = hall.desk.in_column(Column.RUNNING)
    ask(hall, FILM, FILM)
    hall.tools.report(number, "Steht.", ["b1.png"])
    hall.tools.hand_over(number, "Fehlt: Ton", ["b2.png"])
    hall.tools.submit(number, "", ["b3.png"], "Probiert")
    assert hall.desk.board.question(hall.office, 2).files == (FILM,)
    noted = {entry.what: entry.files for entry in hall.desk.detail(number).entries if entry.files}
    assert noted == {
        What.COMMENTED: ("b1.png",),
        What.HANDED_OVER: ("b2.png",),
        What.SUBMITTED: ("b3.png",),
    }
    card, question = hall.tools.card(number), hall.tools.card(2)
    assert all(f"Dateien: b{each}.png" in card for each in (1, 2, 3))
    assert f"Dateien: {FILM}" in question
    copy = hall.desk.board.as_markdown(hall.office, "Hafen", speaking(Language.GERMAN))
    assert copy.count("Dateien: ") == 3
    hall.desk.answer(2)
    assert hall.desk.board.question(hall.office, 2).files == (FILM,)
    assert [each.files for each in hall.desk.board.handovers(hall.office)] == [("b2.png",)]


def test_one_wrong_file_and_nothing_happens(hall: Hall) -> None:
    number = hall.desk.in_column(Column.RUNNING)
    before = hall.desk.detail(number)
    for step in (
        lambda: ask(hall, FILM, "weg.png"),
        lambda: ask(hall, *(f"b{each}.png" for each in range(11))),
        lambda: hall.tools.report(number, "Steht.", ["weg.png"]),
        lambda: hall.tools.hand_over(number, "Fehlt", ["weg.png"]),
        lambda: hall.tools.submit(number, "", ["weg.png"]),
        lambda: hall.tools.give_back(number, "", ["weg.png"]),
    ):
        with pytest.raises(RefusedError):
            step()
    assert hall.desk.detail(number) == before
    assert not hall.desk.board.look(hall.office).contents.questions


def test_the_server_of_a_session_knows_where_its_project_is(hall: Hall) -> None:
    desk = desk_of(str(hall.own), hall.office, GAME.id)
    number = hall.desk.add()
    desk.report(number, "Steht.", [FILM])
    assert hall.desk.detail(number).entries[-1].files == (FILM,)


def test_a_desk_without_a_project_refuses_files(hall: Hall) -> None:
    desk = ToolDesk(hall.desk.board, hall.office, GAME, speaking(Language.GERMAN), hall.desk.clock)
    with pytest.raises(RefusedError) as caught:
        desk.report(hall.desk.add(), "Steht.", [FILM])
    assert caught.value.reason is Reason.FILES_UNKNOWN


def test_an_older_file_keeps_everything_and_gets_room_for_files(tmp_path: Path) -> None:
    """Auch, wenn zwei Programme sie zugleich zum ersten Mal öffnen oder der Umstieg abbrach."""
    before = Desk(tmp_path)
    before.add()
    before.ask(1)
    before.board.comment("hafen", 1, "Alt", USER)
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        file.executescript(
            "ALTER TABLE question DROP COLUMN files; ALTER TABLE entry DROP COLUMN files;"
            "ALTER TABLE question DROP COLUMN meant_for; ALTER TABLE question DROP COLUMN delivery;"
            "ALTER TABLE reform DROP COLUMN rule; DROP TABLE meeting;"
            "ALTER TABLE observation DROP COLUMN reform;"
            "ALTER TABLE card DROP COLUMN handed_in; ALTER TABLE card DROP COLUMN only_if;"
            "ALTER TABLE card DROP COLUMN evidence;"
            "DROP TABLE role;"
            "DROP TABLE guideline; DROP TABLE heard; DROP TABLE pace; DROP TABLE recurring;"
            "ALTER TABLE card DROP COLUMN commission; DROP TABLE commission;"
            "DROP TABLE entrusted;"
            f"PRAGMA user_version = {len(STEPS) - 12};"
        )
    one, other = Desk(tmp_path), Desk(tmp_path)
    for desk in (one, other):
        assert desk.board.question("hafen", 2).files == ()
        assert [each.text for each in desk.detail(1).entries if each.text] == ["Alt"]
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        assert file.execute("PRAGMA user_version").fetchone() == (len(STEPS),)
