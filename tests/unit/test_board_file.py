"""`board.db`: mehrere Prozesse zugleich, Umstieg des Aufbaus, und nichts wird überschrieben."""

import contextlib
import multiprocessing
import shutil
import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

import pytest

from officorama.board.adapters import board_file
from officorama.board.adapters.board_file import NAME, STEPS, BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Priority, Texts
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rules import Draft, QuestionDraft
from tests.unit.boards import ART, FOR_GAME, GAME, NOON, Desk, broken, refused

CARDS = 25
WORKERS = 3


class _Barrier(Protocol):
    def wait(self) -> int: ...


class _Results(Protocol):
    def put(self, obj: tuple[str, list[int]], /) -> None: ...


def take_everything(folder: Path, name: str, together: _Barrier, results: _Results) -> None:
    """Läuft in einem eigenen Prozess, wie später der Server einer Sitzung."""
    board = Board(BoardFile(folder, patience=30), lambda: datetime.now(UTC))
    actor, won = Actor(name, name, "Spiel"), list[int]()
    for number in range(1, CARDS + 1):
        together.wait()
        with contextlib.suppress(RefusedError):
            board.take("hafen", number, actor)
            won.append(number)
    results.put((name, won))


def open_a_new_board(folder: Path, name: str, together: _Barrier, results: _Results) -> None:
    board = Board(BoardFile(folder, patience=30), lambda: datetime.now(UTC))
    together.wait()
    numbers = [board.create("hafen", Draft(Texts(name)), USER) for _ in range(CARDS)]
    results.put((name, numbers))


def in_processes(
    work: Callable[[Path, str, _Barrier, _Results], None], folder: Path
) -> dict[str, list[int]]:
    context = multiprocessing.get_context("spawn")
    together, results = context.Barrier(WORKERS), context.Queue()
    workers = [
        context.Process(target=work, args=(folder, f"p{number}", together, results), daemon=True)
        for number in range(WORKERS)
    ]
    for worker in workers:
        worker.start()
    found = dict(results.get(timeout=60) for _ in workers)
    for worker in workers:
        worker.join(30)
        assert worker.exitcode == 0
    return found


def test_of_several_processes_exactly_one_gets_each_card(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    for _ in range(CARDS):
        desk.add()
    won = in_processes(take_everything, tmp_path)
    assert sorted(number for numbers in won.values() for number in numbers) == [
        *range(1, CARDS + 1)
    ]
    for name, numbers in won.items():
        for number in numbers:
            holder = desk.card(number).holder
            assert holder
            assert holder.id == name
            assert len(desk.detail(number).entries) == 2  # angelegt, einmal genommen


def test_several_processes_begin_the_same_board_at_once(tmp_path: Path) -> None:
    numbers = in_processes(open_a_new_board, tmp_path)
    everything = sorted(number for each in numbers.values() for number in each)
    assert everything == [*range(1, WORKERS * CARDS + 1)]


def test_two_offices_have_the_same_numbers_and_nothing_else_in_common(tmp_path: Path) -> None:
    harbour, club = Desk(tmp_path), Desk(tmp_path, "verein")
    assert (harbour.add("Kran"), club.add("Startseite")) == (1, 1)
    harbour.board.take("hafen", 1, GAME)
    club.board.comment("verein", 1, "nur hier", GAME)
    harbour.ask()
    with refused(Reason.UNKNOWN):
        club.add(needs=(harbour.ask(),))
    club.board.hide_card("verein", 1, USER)
    assert (harbour.card(1).texts.title, harbour.card(1).holder) == ("Kran", GAME)
    assert (harbour.card(1).hidden, club.card(1).holder) == (False, None)
    assert len(harbour.detail(1).entries) == 2


def test_everything_is_still_there_after_a_restart(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    card = desk.add("Kran", priority=Priority.HIGH, meant_for=Meant("Spiel 1", GAME.id))
    desk.board.take("hafen", card, GAME)
    draft = QuestionDraft("Offen?", ("Ja", "Nein"), "Nein", "Es stürmt.", card)
    question = desk.board.ask("hafen", draft, GAME)
    desk.answer(question)
    texts = Texts("Kran", "„Ä“ ß 🏗", "50 Kisten", ("a/ü.gd",), (question,))
    desk.board.edit("hafen", card, lambda _: texts, 1, GAME)
    again = Desk(tmp_path)
    assert again.card(card).texts == texts
    assert again.detail(card) == desk.detail(card)
    assert again.board.look("hafen") == desk.board.look("hafen")
    assert again.board.question("hafen", question).asked_at.astimezone(UTC) > NOON


def test_looking_creates_no_file(tmp_path: Path) -> None:
    folder = tmp_path / "Officorama"
    desk = Desk(folder)
    assert (desk.titles(Column.IDEAS), desk.board.look("hafen").change) == ([], 0)
    assert Counting(BoardFile(folder)).tallies() == {}
    assert not folder.exists()
    desk.add()
    assert (folder / NAME).is_file()


NEXT_STEP = "ALTER TABLE card ADD COLUMN colour TEXT NOT NULL DEFAULT 'blau';"


def columns_of_card(folder: Path) -> list[str]:
    with closing(sqlite3.connect(folder / NAME)) as file:
        return [row[1] for row in file.execute("PRAGMA table_info(card)")]


def test_a_new_layout_keeps_everything(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.board.take("hafen", desk.add("Kran"), GAME)
    before = desk.detail(1)
    newer = BoardFile(tmp_path, (*STEPS, NEXT_STEP))
    assert Board(newer, desk.clock).card("hafen", 1) == before
    assert columns_of_card(tmp_path)[-1] == "colour"
    newer.changes()  # Noch einmal geöffnet: Der Schritt läuft kein zweites Mal.


def test_a_layout_that_fails_changes_nothing(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.add("Kran")
    with broken("lässt sich nicht benutzen"):
        BoardFile(tmp_path, (*STEPS, NEXT_STEP + "DROP TABLE gibtesnicht;")).changes()
    assert "colour" not in columns_of_card(tmp_path)
    assert desk.titles(Column.NEXT) == ["Kran"]


def test_two_that_change_the_layout_at_once_do_it_once(tmp_path: Path) -> None:
    Desk(tmp_path).add()
    newer = BoardFile(tmp_path, (*STEPS, NEXT_STEP), patience=30)
    together, problems = threading.Barrier(4), list[Exception]()

    def change() -> None:
        together.wait()
        try:
            newer.changes()
        except Exception as error:
            problems.append(error)

    threads = [threading.Thread(target=change) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert problems == []
    assert columns_of_card(tmp_path).count("colour") == 1


def attempts(folder: Path) -> list[Callable[[], object]]:
    desk = Desk(folder)
    return [desk.add, lambda: desk.titles(Column.IDEAS), BoardFile(folder).changes]


def test_a_newer_file_stays_as_it_is(tmp_path: Path) -> None:
    Desk(tmp_path).add()
    BoardFile(tmp_path, (*STEPS, NEXT_STEP)).changes()
    before = (tmp_path / NAME).read_bytes()
    for attempt in attempts(tmp_path):
        with broken("von einem neueren Officorama"):
            attempt()
    assert (tmp_path / NAME).read_bytes() == before


def test_a_damaged_file_stays_as_it_is(tmp_path: Path) -> None:
    rubbish = b"Das war einmal ein Board. " * 400
    (tmp_path / NAME).write_bytes(rubbish)
    for attempt in attempts(tmp_path):
        with broken("ist beschädigt und bleibt, wie sie ist"):
            attempt()
    assert [path.name for path in tmp_path.iterdir()] == [NAME]
    assert (tmp_path / NAME).read_bytes() == rubbish


def test_a_foreign_database_is_not_taken_over(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        file.execute("CREATE TABLE card (rezept TEXT)")
    with broken("already exists"):
        Desk(tmp_path).add()
    assert columns_of_card(tmp_path) == ["rezept"]


def test_whoever_writes_waits_for_the_other_but_not_forever(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.add("Kran")
    impatient = Board(BoardFile(tmp_path, patience=0.05), desk.clock)
    with closing(sqlite3.connect(tmp_path / NAME, autocommit=True)) as other:
        other.execute("BEGIN IMMEDIATE")
        with broken("ist gerade gesperrt"):
            impatient.take("hafen", 1, GAME)
        assert impatient.card("hafen", 1).card.holder is None  # Lesen geht dabei weiter.
        patient = threading.Thread(target=desk.board.take, args=("hafen", 1, GAME))
        patient.start()
        patient.join(0.2)
        assert patient.is_alive()
        other.execute("ROLLBACK")
        patient.join(30)
    assert desk.card(1).holder == GAME


def test_a_new_file_somebody_else_has_locked_is_not_waited_for_forever(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / NAME, autocommit=True)) as other:
        other.execute("PRAGMA user_version = 0")
        other.execute("CREATE TABLE anfang (x)")
        other.execute("BEGIN IMMEDIATE")
        with broken("ist gerade gesperrt"):
            BoardFile(tmp_path, patience=0.05).changes()


def test_a_step_that_breaks_off_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Die Karte ist schon geschrieben, der Verlauf noch nicht."""
    desk = Desk(tmp_path)
    desk.add("Kran")
    before = desk.detail(1)

    def full(*_: object) -> None:
        raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as patched:
        patched.setattr(board_file._Sheet, "add", full)  # pyright: ignore[reportPrivateUsage]
        with broken("disk is full"):
            desk.board.take("hafen", 1, GAME)
    assert desk.detail(1) == before


def test_without_a_place_for_the_file_it_says_so(tmp_path: Path) -> None:
    (tmp_path / "datei").write_text("kein Ordner", encoding="utf-8")
    with broken("lässt sich nicht anlegen"):
        Desk(tmp_path / "datei").add()


def test_after_everybody_closed_it_one_file_is_everything(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.add("Kran", meant_for=FOR_GAME)
    copy = tmp_path / "kopie"
    copy.mkdir()
    shutil.copy(tmp_path / NAME, copy / NAME)
    assert Desk(copy).titles(Column.NEXT) == ["Kran"]


def test_the_numbers_for_the_state(tmp_path: Path) -> None:
    desk, club = Desk(tmp_path), Desk(tmp_path, "verein")
    counting = Counting(BoardFile(tmp_path))
    question = desk.ask()
    for column in (Column.IDEAS, Column.CHECKING, Column.DONE, Column.DONE):
        desk.in_column(column)
    desk.board.hide_card("hafen", desk.add(), USER)
    club.add()
    tallies = counting.tallies()
    hafen = tallies["hafen"]
    assert (hafen.questions, hafen.reopened, tallies["verein"].columns[Column.NEXT]) == (1, 0, 1)
    assert hafen.columns == {
        Column.IDEAS: 1,
        Column.NEXT: 0,
        Column.RUNNING: 0,
        Column.CHECKING: 1,
        Column.DONE: 2,
    }
    assert hafen.change == desk.board.look("hafen").change

    desk.board.reopen("hafen", 3, ART, "Kiste fällt")
    desk.answer(question)
    after = counting.tallies()
    assert after["verein"] is tallies["verein"]  # Dort war nichts, also auch nichts neu gelesen.
    assert (after["hafen"].questions, after["hafen"].reopened) == (0, 1)
    assert after["hafen"].change > hafen.change


def test_what_happened_since_a_moment(tmp_path: Path) -> None:
    file = BoardFile(tmp_path)
    assert file.changes_since(NOON - timedelta(days=1)) == 0
    Desk(tmp_path).add()
    Desk(tmp_path, "verein").add()
    assert file.changes_since(NOON - timedelta(days=1)) == 2
    assert file.changes_since(NOON + timedelta(days=365)) == 0
