"""Sicherungen auf der Platte: laufendes Schreiben, volle Platte, fehlendes Ziel, kaputte Datenbank,
und zurück. Geprüft wird immer, was am Ende am Board hängt."""

import errno
import os
import sqlite3
import threading
from collections.abc import Callable, Generator
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.board.adapters import snapshots
from officorama.board.adapters.backup_folders import BackupFolders
from officorama.board.adapters.board_file import NAME, STEPS, BoardCopy, BoardFile
from officorama.board.adapters.board_paper import PLACE, BoardPaper
from officorama.board.application import safekeeping
from officorama.board.application.board import Board
from officorama.board.application.copying import Copying, Project
from officorama.board.application.counting import Counting
from officorama.board.application.safekeeping import AGAIN, Safekeeping
from officorama.board.domain.actors import USER
from officorama.board.domain.backups import KEPT, Aspect, Backup, Fate, Occasion
from officorama.board.domain.card import Column, OnlyIf, Texts
from officorama.board.domain.guidelines import Pace
from officorama.board.domain.history import What
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.measuring import Figures
from officorama.board.domain.reforms import ReformDraft
from officorama.board.domain.refusals import Reason
from officorama.board.ports.vault import Health
from officorama.buero.domain.returning import as_task_file
from tests.unit.boards import GAME, LEAD, NOON, Desk, broken, moved_out, refused
from tests.unit.language import german
from tests.unit.test_board_file import NEXT_STEP


class Office:
    """Das eigene Verzeichnis des Programms, ein anderes Laufwerk und die Uhr."""

    def __init__(self, folder: Path, patience: float = 0.05) -> None:
        self.home = folder / "Officorama"
        self.drive = folder / "E"
        self.drive.mkdir()
        self.own = self.home / "sicherungen"
        self.now = NOON
        self.chosen: str | None = None
        self.desk = Desk(self.home)
        self.store = BoardFile(self.home)
        self.vault = BackupFolders(
            self.home, lambda: self.chosen, os.path.isdir, lambda: self.now, patience
        )
        self.keeping = Safekeeping(self.store, self.vault, lambda: self.now)

    def later(self, days: float = 0, **more: float) -> None:
        self.now += timedelta(days=days, **more)

    def attend(self) -> str:
        """Was nicht ging, oder nichts."""
        problem = self.keeping.attend().problem
        return german(problem) if problem else ""

    def names(self) -> list[str]:
        return [backup.name for backup in self.keeping.kept()]

    def files(self, folder: Path) -> list[str]:
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []

    def restore(self, name: str, office: str = "hafen") -> None:
        """Ansehen und bestätigen."""
        self.keeping.restore(office, name, self.keeping.preview(office, name).change)

    def damage(self) -> bytes:
        rubbish = b"Das war einmal ein Board. " * 400
        (self.home / NAME).write_bytes(rubbish)
        return rubbish


@pytest.fixture
def office(tmp_path: Path) -> Office:
    return Office(tmp_path)


def stamp(at: datetime, occasion: str) -> str:
    return f"{at.astimezone():%Y-%m-%d-%H%M%S}-{occasion}"


@contextmanager
def full_disk(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Der Entwurf steht schon da, wenn der Platz ausgeht."""

    def full(_: int) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    with monkeypatch.context() as patched:
        patched.setattr(snapshots.os, "fsync", full)
        yield


def test_nothing_to_keep_creates_nothing(office: Office) -> None:
    standing = office.keeping.attend()
    assert (standing.last, standing.problem) == (None, None)
    assert not office.home.exists()


def test_once_a_day(office: Office) -> None:
    office.desk.add("Kran")
    assert office.attend() == ""
    office.later(minutes=5)
    assert office.attend() == ""
    first = stamp(NOON, "taeglich")
    assert office.names() == [first]
    assert office.files(office.own) == [f"board-{first}.db"]
    office.later(days=1)
    assert office.attend() == ""
    assert office.names() == [stamp(office.now, "taeglich"), first]
    last = office.keeping.attend().last
    assert last == office.now


def test_after_a_restart_the_one_from_today_counts(office: Office) -> None:
    office.desk.add()
    office.attend()
    office.later(minutes=1)
    again = Safekeeping(office.store, office.vault, lambda: office.now)
    assert again.attend().last == NOON
    assert len(office.names()) == 1


def test_after_thirty_days_a_backup_goes_and_foreign_files_stay(office: Office) -> None:
    office.desk.add()
    office.attend()
    foreign = [office.own / "board-urlaub.db", office.own / f"{stamp(NOON, 'taeglich')}.txt"]
    for file in foreign:
        file.write_text("meins", encoding="utf-8")
    office.later(days=KEPT.days)
    office.attend()
    assert len(office.names()) == 2
    office.later(days=1)
    office.attend()
    assert office.names() == [
        stamp(office.now, "taeglich"),
        stamp(office.now - timedelta(days=1), "taeglich"),
    ]
    assert all(file.is_file() for file in foreign)


def test_while_nobody_knows_how_long_they_stay_every_one_does(office: Office) -> None:
    office.desk.add()
    stays: list[timedelta | None] = [None]
    office.keeping = Safekeeping(office.store, office.vault, lambda: office.now, lambda: stays[0])
    office.attend()
    office.later(days=400)
    office.attend()
    assert len(office.names()) == 2
    stays[0] = timedelta(days=7)
    office.later(days=1)
    office.attend()
    assert len(office.names()) == 2


def test_without_a_new_backup_every_old_one_stays(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    office.desk.add()
    office.attend()
    office.later(days=1)
    office.attend()
    office.later(days=60)

    with full_disk(monkeypatch):
        assert "ist kein Platz mehr" in office.attend()
    assert len(office.names()) == 2


def test_a_backup_while_others_keep_writing(tmp_path: Path) -> None:
    """Jede Karte legen sie zusammen mit ihrem Eintrag an. Halbes darf nie darin stehen."""
    office = Office(tmp_path, patience=5)
    stop, problems = threading.Event(), list[Exception]()

    def write(name: str) -> None:
        desk = Desk(office.home)
        try:
            while not stop.is_set():
                desk.add(name)
        except Exception as error:
            problems.append(error)

    office.desk.add("Erste")
    writers = [threading.Thread(target=write, args=(f"Karte {n}",)) for n in range(3)]
    for writer in writers:
        writer.start()
    try:
        backups = list[Backup]()
        for _ in range(8):
            office.later(seconds=1)
            backups.append(office.keeping.save(Occasion.DAILY))
    finally:
        stop.set()
        for writer in writers:
            writer.join(30)
    assert problems == []
    counts = list[int]()
    for backup in backups:
        with office.vault.open(backup).reading("hafen") as sheet:
            cards = sheet.contents().cards
            assert [len(sheet.entries(number)) for number in cards] == [1] * len(cards)
        counts.append(len(cards))
    assert counts == sorted(counts)
    assert counts[0] >= 1


def test_somebody_in_the_middle_of_writing_is_not_in_it(office: Office) -> None:
    office.desk.add("Kran")
    with closing(sqlite3.connect(office.home / NAME, autocommit=True)) as other:
        other.execute("BEGIN IMMEDIATE")
        other.execute("UPDATE card SET title = 'halb'")
        assert office.attend() == ""
        other.execute("ROLLBACK")
    [backup] = office.keeping.kept()
    with office.vault.open(backup).reading("hafen") as sheet:
        assert sheet.contents().cards[1].texts.title == "Kran"


def test_a_full_disk_is_said_and_tried_again_later(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    office.desk.add()
    with full_disk(monkeypatch):
        assert "ist kein Platz mehr" in office.attend()
    assert office.files(office.own) == []  # Auch kein halber Rest.
    office.later(minutes=1)
    assert "ist kein Platz mehr" in office.attend()  # Noch nicht wieder versucht.
    standing = office.keeping.attend()
    assert (standing.last, standing.since) == (None, NOON)
    office.later(seconds=AGAIN.total_seconds())
    assert office.attend() == ""
    assert len(office.names()) == 1


def test_a_backup_that_cannot_be_opened_does_not_count(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    office.desk.add()
    reading = Path.read_bytes

    def half(path: Path) -> bytes:
        return reading(path)[:5000]

    with monkeypatch.context() as patched:  # Die Platte behält etwas anderes, als sie bekam.
        patched.setattr(Path, "read_bytes", half)
        assert "beschädigt" in office.attend()
    assert office.names() == []


def test_a_file_that_opens_but_is_not_whole(office: Office) -> None:
    office.desk.add()
    with closing(sqlite3.connect(office.home / NAME, autocommit=True)) as file:
        file.execute("PRAGMA writable_schema = ON")
        file.execute("DELETE FROM sqlite_schema WHERE name = 'entry_of'")
    assert "beschädigt" in office.attend()
    assert office.vault.health() is Health.DAMAGED
    assert office.names() == []


def test_the_chosen_folder_is_gone(office: Office) -> None:
    office.desk.add()
    office.chosen = str(office.drive)
    assert office.attend() == ""
    assert office.files(office.drive) == [f"board-{stamp(NOON, 'taeglich')}.db"]
    away = office.drive.rename(office.drive.with_name("abgezogen"))
    office.later(days=1)
    assert "gibt es nicht, oder sein Laufwerk" in office.attend()
    assert not office.drive.exists()  # Angelegt wird er nicht.
    [aside] = office.keeping.kept()
    assert aside.aside
    assert office.keeping.attend().last is None  # Wo der Nutzer sie haben will, ist keine.
    office.later(seconds=AGAIN.total_seconds())
    office.attend()
    assert len(office.names()) == 1  # Beiseite auch nur eine am Tag.

    away.rename(office.drive)
    office.later(seconds=AGAIN.total_seconds())
    assert office.attend() == ""
    assert office.keeping.attend().last == office.now
    assert [backup.aside for backup in office.keeping.kept()] == [False, True, False]


def test_no_place_anywhere(office: Office) -> None:
    office.desk.add()
    office.own.write_text("kein Ordner", encoding="utf-8")
    assert "lässt sich nichts schreiben" in office.attend()
    office.chosen = str(office.drive.with_name("fort"))
    assert "gibt es nicht" in office.attend()
    with broken("lässt sich nichts schreiben"):
        office.keeping.save(Occasion.RESTORE)
    office.chosen = None
    with broken("lässt sich nichts schreiben"):
        office.keeping.save(Occasion.RESTORE)


def test_another_folder_gets_its_first_one_at_once(office: Office) -> None:
    office.desk.add()
    office.attend()
    office.chosen = str(office.drive)
    office.later(minutes=1)
    assert office.attend() == ""
    assert office.files(office.drive) == [f"board-{stamp(office.now, 'taeglich')}.db"]
    assert [backup.aside for backup in office.keeping.kept()] == [False, True]


def test_on_the_same_drive(office: Office, monkeypatch: pytest.MonkeyPatch) -> None:
    office.desk.add()
    assert (office.vault.folder, office.vault.same_drive()) == (str(office.own), True)
    office.chosen = str(office.drive)
    assert (office.vault.folder, office.vault.same_drive()) == (str(office.drive), True)
    looking = Path.stat

    def stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        found = looking(path, follow_symlinks=follow_symlinks)
        return os.stat_result((*found[:2], found[2] + (path == office.drive), *found[3:10]))

    monkeypatch.setattr(Path, "stat", stat)
    assert not office.vault.same_drive()
    office.chosen = str(office.drive.with_name("fort"))
    assert not office.vault.same_drive()


def test_a_folder_that_vanishes_in_between(office: Office, monkeypatch: pytest.MonkeyPatch) -> None:
    def there(_: str) -> bool:
        return True

    office.chosen = str(office.drive.with_name("fort"))
    monkeypatch.setattr(office.vault, "_there", there)
    assert not office.vault.same_drive()
    assert office.keeping.kept() == []


def test_back_and_back_again(office: Office) -> None:
    desk = office.desk
    crane, light = desk.add("Kran"), desk.add("Leuchtturm")
    question = desk.ask()
    office.attend()
    before = desk.board.look("hafen").contents

    office.later(hours=1)
    desk.board.edit("hafen", crane, lambda _: Texts("Neuer Kran", "anders"), 1, USER)
    desk.board.take("hafen", light, GAME)
    desk.answer(question)
    newer = desk.add("Später dazu")
    after = desk.board.look("hafen").contents

    [name] = office.names()
    preview = office.keeping.preview("hafen", name)
    assert [(change.then.number, change.fate) for change in preview.back.changes] == [
        (crane, Fate.CHANGES),
        (light, Fate.CHANGES),
        (question, Fate.CHANGES),
        (newer, Fate.HIDES),
    ]
    assert preview.back.changes[1].aspects == (Aspect.COLUMN, Aspect.WORK)
    assert preview.back.history == ()  # Der Verlauf ist noch ganz da.
    assert desk.board.look("hafen").contents == after  # Ansehen ändert nichts.

    office.later(minutes=1)
    office.restore(name)
    now = desk.board.look("hafen").contents
    assert desk.titles(Column.NEXT) == ["Kran", "Leuchtturm"]
    assert {**now.cards, crane: before.cards[crane]} == {
        **before.cards,
        newer: replace(after.cards[newer], hidden=True),
    }
    assert now.questions[question] == replace(before.questions[question], version=3)
    # Was überschrieben wurde, steht im Verlauf.
    entry = desk.detail(crane).entries[-1]
    assert (entry.what, entry.who, entry.before) == (
        What.RESTORED,
        USER,
        {"titel": "Neuer Kran", "beschreibung": "anders"},
    )
    assert datetime.fromisoformat(entry.text) == NOON
    assert desk.history(newer)[-1] is What.HIDDEN
    assert desk.add("Danach") == newer + 1  # Keine Nummer zweimal.

    back = stamp(office.now, "wiederherstellen")
    assert office.names()[0] == back
    office.later(minutes=1)
    office.restore(back)
    again = desk.board.look("hafen").contents
    assert again.cards[crane].texts == after.cards[crane].texts
    assert again.cards[light] == after.cards[light]
    assert again.cards[newer] == after.cards[newer]
    assert again.questions[question].answer == "Ja"


def test_a_handover_without_a_card_comes_back_too(office: Office) -> None:
    office.desk.add()
    office.desk.board.hand_over("hafen", None, "Alles geprüft.", GAME)
    backup = office.keeping.save(Occasion.DAILY)
    for rest in office.home.glob(f"{NAME}*"):
        rest.unlink()
    office.desk.add("Tor")
    office.restore(backup.name)
    assert [each.text for each in office.desk.board.handovers("hafen")] == ["Alles geprüft."]


def test_two_in_one_second_are_two(office: Office) -> None:
    office.desk.add("Kran")
    office.attend()
    office.desk.add("Kai")
    office.restore(office.names()[0])
    [first, _] = office.names()
    office.restore(first)
    assert len(office.names()) == 3
    assert office.desk.titles(Column.NEXT) == ["Kran", "Kai"]
    office.restore(office.names()[0])
    assert office.desk.titles(Column.NEXT) == ["Kran"]


def test_old_ones_copied_to_the_new_folder_are_there_once(office: Office) -> None:
    office.desk.add()
    office.attend()
    [backup] = office.keeping.kept()
    file = snapshots.file_of(backup)
    (office.drive / file).write_bytes((office.own / file).read_bytes())
    office.chosen = str(office.drive)
    assert office.attend() == ""
    assert office.keeping.kept() == [backup]


def test_other_offices_stay_as_they_are(office: Office) -> None:
    club = Desk(office.home, "verein")
    office.desk.add("Kran")
    club.add("Startseite")
    office.attend()
    office.desk.add("Kai")
    club.add("Kalender")
    before = club.board.look("verein")
    office.restore(office.names()[0])
    assert office.desk.titles(Column.NEXT) == ["Kran"]
    assert club.board.look("verein") == before


def test_only_what_the_user_has_seen(office: Office) -> None:
    office.desk.add("Kran")
    office.attend()
    [name] = office.names()
    office.desk.add("Kai")
    seen = office.keeping.preview("hafen", name).change
    office.desk.add("Mole")
    with refused(Reason.MOVED_ON):
        office.keeping.restore("hafen", name, seen)
    assert len(office.desk.titles(Column.NEXT)) == 3
    assert office.names() == [name]
    # Zweimal geklickt: Beim zweiten Mal ist es schon geschehen.
    seen = office.keeping.preview("hafen", name).change
    office.keeping.restore("hafen", name, seen)
    with refused(Reason.MOVED_ON):
        office.keeping.restore("hafen", name, seen)
    assert office.desk.titles(Column.NEXT) == ["Kran"]


def test_what_the_office_only_notes_does_not_age_the_preview(office: Office) -> None:
    """Kurz nach dem Übernehmen trägt das Büro ein, wie viele zugleich arbeiten sollen."""
    office.desk.add("Kran")
    office.attend()
    [name] = office.names()
    office.desk.add("Kai")
    seen = office.keeping.preview("hafen", name).change
    before = office.desk.board.look("hafen").change
    assert office.desk.board.guidelines.set_pace("hafen", Pace(on=True, at_once=3))
    assert office.desk.board.look("hafen").change != before
    office.keeping.restore("hafen", name, seen)
    assert office.desk.titles(Column.NEXT) == ["Kran"]


def test_somebody_changes_it_while_it_is_being_secured(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    office.desk.add("Kran")
    office.attend()
    [name] = office.names()
    seen = office.keeping.preview("hafen", name).change
    keep = office.vault.keep

    def meanwhile(backup: Backup) -> None:
        keep(backup)
        office.desk.add("Kai")

    monkeypatch.setattr(office.vault, "keep", meanwhile)
    with refused(Reason.MOVED_ON):
        office.keeping.restore("hafen", name, seen)
    assert office.desk.titles(Column.NEXT) == ["Kran", "Kai"]


def test_without_a_backup_of_now_nothing_changes(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    office.desk.add("Kran")
    office.attend()
    [name] = office.names()
    office.desk.add("Kai")
    seen = office.keeping.preview("hafen", name).change
    with full_disk(monkeypatch), broken("ist kein Platz mehr"):
        office.keeping.restore("hafen", name, seen)
    assert office.desk.titles(Column.NEXT) == ["Kran", "Kai"]


def test_breaking_off_in_the_middle_changes_nothing(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:

    office.desk.add("Kran")
    office.desk.ask()
    office.attend()
    [name] = office.names()
    office.desk.board.take("hafen", 1, GAME)
    office.desk.answer(2)
    before = office.desk.board.look("hafen")
    seen = office.keeping.preview("hafen", name).change

    def broken_off(_: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patched:
        patched.setattr(safekeeping, "_before", broken_off)
        with pytest.raises(KeyboardInterrupt):
            office.keeping.restore("hafen", name, seen)
    assert office.desk.board.look("hafen") == before


def test_a_backup_nobody_knows(office: Office) -> None:
    office.desk.add()
    office.attend()
    for name in ("2026-01-01-120000-taeglich", "../board"):
        with refused(Reason.NO_BACKUP):
            office.keeping.preview("hafen", name)
        with refused(Reason.NO_BACKUP):
            office.keeping.restore("hafen", name, 1)


def test_a_damaged_backup(office: Office) -> None:
    office.desk.add("Kran")
    office.attend()
    [name] = office.names()
    file = office.own / f"board-{name}.db"
    file.write_bytes(b"Unsinn " * 900)
    with broken("beschädigt"):
        office.keeping.preview("hafen", name)
    file.unlink()
    file.mkdir()
    with broken("lässt sich nicht lesen"):
        office.keeping.preview("hafen", name)
    office.vault.drop(office.keeping.kept()[0])  # Geht nicht, stört aber niemanden.
    assert office.desk.titles(Column.NEXT) == ["Kran"]


@pytest.mark.parametrize("lost", [False, True])
def test_a_board_that_is_damaged_or_gone_comes_back_whole(office: Office, lost: bool) -> None:
    club = Desk(office.home, "verein")
    office.desk.add("Kran")
    club.add("Startseite")
    # Hier gilt noch `AUFGABEN.md`, am Board hängt nur eine Übergabe.
    office.desk.board.hand_over("turm", None, "Hält.", GAME)
    office.attend()
    [name] = office.names()
    rubbish = office.damage()
    office.later(days=1)
    if lost:
        (office.home / NAME).unlink()
        (office.home / f"{NAME}-wal").write_bytes(b"alt")  # Darf nicht in die neue geraten.
        assert "board.db fehlt" in office.attend()
        assert office.vault.health() is Health.MISSING
    else:
        assert "beschädigt" in office.attend()
    assert office.names() == [name]  # Eine beschädigte zählt nicht als Sicherung.

    preview = office.keeping.preview("hafen", name)
    assert (preview.change, preview.back.changes) == (None, ())
    assert preview.everything
    assert {
        key: (len(value.contents.cards), value.handovers)
        for key, value in preview.everything.items()
    } == {"hafen": (1, 0), "verein": (1, 0), "turm": (0, 1)}
    with refused(Reason.MOVED_ON):
        office.keeping.restore("hafen", name, 1)
    office.keeping.restore("hafen", name, None)
    assert (office.desk.titles(Column.NEXT), club.titles(Column.NEXT)) == (
        ["Kran"],
        ["Startseite"],
    )
    aside = office.home / f"board.defekt-{office.now.astimezone():%Y-%m-%d-%H%M%S}.db"
    assert (aside.read_bytes() if aside.exists() else None) == (None if lost else rubbish)
    assert aside.with_name(f"{aside.name}-wal").exists() is lost
    with refused(Reason.MOVED_ON):  # Zweimal geklickt.
        office.keeping.restore("hafen", name, None)
    assert office.attend() == ""


def test_after_a_loss_first_too_old_then_the_newer_one(office: Office) -> None:
    """Kommentare und Verlauf kommen mit, auch wenn der erste Griff zu alt war."""
    desk = office.desk
    crane = desk.add("Kran")
    desk.board.comment("hafen", crane, "Montag", GAME)
    office.attend()
    [monday] = office.names()
    office.later(days=2)
    desk.board.comment("hafen", crane, "Dienstag", GAME)
    pier = desk.add("Mole")
    desk.board.comment("hafen", pier, "Neu und wichtig", GAME)
    office.attend()
    wednesday = office.names()[0]
    before = {number: desk.detail(number) for number in (crane, pier)}

    office.damage()
    office.restore(monday)
    assert desk.titles(Column.NEXT) == ["Kran"]
    office.later(minutes=1)
    office.restore(wednesday)
    assert desk.titles(Column.NEXT) == ["Kran", "Mole"]
    assert desk.detail(crane).entries == before[crane].entries
    *entries, last = desk.detail(pier).entries
    assert (tuple(entries), last.what) == (before[pier].entries, What.RESTORED)
    # Beim nächsten Mal fehlt nichts mehr.
    again = office.keeping.preview("hafen", wednesday).back
    assert (again.changes, again.history) == ((), ())


def test_only_comments_are_missing(office: Office) -> None:
    desk = office.desk
    crane = desk.add("Kran")
    office.attend()
    old = office.names()[0]
    office.later(days=1)
    desk.board.comment("hafen", crane, "Passt", GAME)
    office.attend()
    newer = office.names()[0]
    office.damage()
    office.restore(old)
    preview = office.keeping.preview("hafen", newer)
    assert preview.back.changes == ()
    assert [entry.text for entry in preview.back.history] == ["Passt"]
    office.keeping.restore("hafen", newer, preview.change)
    assert desk.history(crane) == [What.CREATED, What.COMMENTED]
    with refused(Reason.MOVED_ON):  # Zweimal geklickt.
        office.keeping.restore("hafen", newer, preview.change)
    assert desk.history(crane) == [What.CREATED, What.COMMENTED]


def test_somebody_starts_anew_before_the_board_comes_back(office: Office) -> None:
    """`board.db` ist weg, und eine Sitzung legt schon wieder etwas an."""
    desk = office.desk
    crane = desk.add("Kran")
    desk.board.comment("hafen", crane, "Hält", GAME)
    storm = desk.ask()
    desk.answer(storm)
    office.attend()
    [name] = office.names()
    for file in office.home.glob(f"{NAME}*"):
        file.unlink()
    desk.clock.now += timedelta(days=1)
    assert desk.add("Neuer Anfang") == crane
    assert desk.add("Noch eine Karte") == storm
    office.later(days=2)
    office.restore(name)
    detail = desk.detail(crane)
    assert detail.card.texts.title == "Kran"
    assert [(entry.what, entry.text) for entry in detail.entries[:3]] == [
        (What.CREATED, ""),
        (What.COMMENTED, "Hält"),
        (What.CREATED, ""),  # Die neue. Wie sie hieß, steht im letzten Eintrag.
    ]
    assert dict(detail.entries[-1].before) == {"titel": "Neuer Anfang"}
    # Nummer 2 ist jetzt eine Karte. Der Verlauf der Frage gehört nicht dazu.
    assert desk.card(storm).texts.title == "Noch eine Karte"
    assert desk.history(storm) == [What.CREATED]


def test_a_number_that_means_something_else_stays_in_sight(office: Office) -> None:
    """Damals galt die Datei, und `board.db` war seitdem einmal weg."""
    desk = office.desk
    desk.add("Kran")
    storm = desk.ask()
    moved_out(office.home)
    beside = desk.add("Mole")
    office.attend()
    [name] = office.names()
    for file in office.home.glob(f"{NAME}*"):
        file.unlink()
    desk.add("Neuer Anfang")
    assert desk.add("Noch eine Karte") == storm
    office.later(days=1)
    back = office.keeping.preview("hafen", name).back
    assert (back.to_file, back.left_out, back.in_sight) == (True, (storm,), {storm, beside})
    office.restore(name)
    contents = desk.board.look("hafen").contents
    assert {number for number, card in contents.cards.items() if not card.hidden} == {
        storm,
        beside,
    }


def test_a_card_comes_back_with_the_answer_it_waits_for(office: Office) -> None:
    """Sonst ginge sie nach dem Zurückholen bei jeder Antwort los (docs/adr/0087)."""
    desk = office.desk
    question = desk.ask()
    only = (OnlyIf(question, ("Ja",)),)
    number = desk.add("Endfassung", needs=(question,), only_if=only)
    desk.answer(question, "Nein")
    office.attend()
    [name] = office.names()
    desk.board.edit("hafen", number, lambda texts: replace(texts, needs=(), only_if=()), 1, USER)
    desk.answer(question, "Ja", version=2)
    assert desk.detail(number).waits_for == ()
    office.later(days=1)
    office.restore(name)
    assert desk.detail(number).card.texts.only_if == only
    assert desk.detail(number).waits_for == (question,)
    version = desk.board.look("hafen").contents.questions[question].version
    desk.answer(question, "Ja", version)
    assert desk.detail(number).waits_for == ()


def test_what_a_card_waited_for_is_knowledge_by_now(office: Office) -> None:
    """`board.db` ist weg, und die Nummer, auf die eine Karte wartet, bekommt ein Eintrag."""
    desk = office.desk
    crane, pier = desk.add("Kran"), desk.add("Mole")
    desk.board.edit("hafen", crane, lambda texts: replace(texts, needs=(pier,)), 1, USER)
    assert desk.detail(crane).waits_for == (pier,)
    office.attend()
    [name] = office.names()
    for file in office.home.glob(f"{NAME}*"):
        file.unlink()
    assert desk.add("Neuer Anfang") == crane
    draft = InsightDraft(Kind.TECHNIQUE, "Langsam drehen")
    assert desk.board.knowledge.note("hafen", draft, GAME) == pier
    office.later(days=1)
    assert office.keeping.preview("hafen", name).back.left_out == (pier,)
    office.restore(name)

    detail = desk.detail(crane)
    assert (detail.card.texts.title, detail.card.texts.needs) == ("Kran", (pier,))
    assert detail.waits_for == ()  # Auf Wissen wartet niemand.
    look = desk.board.look("hafen")
    assert look.contents.insights[pier].title == "Langsam drehen"
    tally = Counting(office.store).tallies()["hafen"]
    assert [each.number for each in tally.coming] == [crane]
    project = office.home.parent / "Hafen"
    project.mkdir()
    Copying(office.store, BoardPaper()).write(Project("hafen", "Hafen", str(project)))
    copy = (project / PLACE).read_text(encoding="utf-8")
    assert "Kran" in copy
    assert "Langsam drehen" in copy
    # Auch beim Übernehmen lässt sich das Board so noch neben die Datei halten.
    assert "| 1 | Kran | Spiel |  |  |" in as_task_file(look.contents)


def test_a_board_somebody_holds_stays_in_place(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unter Windows lässt sich eine offene Datei nicht ersetzen."""
    office.desk.add("Kran")
    office.attend()
    [name] = office.names()
    rubbish = office.damage()
    before = office.files(office.home)
    moving = os.replace

    def held(source: Path, target: Path) -> None:
        if source.name == f"{NAME}.zurueck":
            raise PermissionError(errno.EACCES, "Zugriff verweigert")
        moving(source, target)

    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", held)
        with broken("ist gerade in Benutzung"):
            office.keeping.restore("hafen", name, None)
    assert office.files(office.home) == before
    assert (office.home / NAME).read_bytes() == rubbish
    office.keeping.restore("hafen", name, None)
    assert office.desk.titles(Column.NEXT) == ["Kran"]


def test_somebody_who_only_looks_is_waited_for(
    office: Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    office.desk.add("Kran")
    office.attend()
    [name] = office.names()
    office.damage()
    moving, looking = os.replace, iter([True, True])

    def held(source: Path, target: Path) -> None:
        if source.name == NAME and next(looking, False):
            raise PermissionError(errno.EACCES, "Zugriff verweigert")
        moving(source, target)

    monkeypatch.setattr(os, "replace", held)
    office.keeping.restore("hafen", name, None)
    assert office.desk.titles(Column.NEXT) == ["Kran"]
    assert next(looking, None) is None


def test_no_place_for_the_board_itself(office: Office, tmp_path: Path) -> None:
    office.desk.add()
    office.chosen = str(office.drive)
    office.attend()
    [name] = office.names()
    office.home.rename(tmp_path / "weg")
    office.home.write_text("kein Ordner", encoding="utf-8")
    with broken("lässt sich nicht anlegen"):
        office.keeping.restore("hafen", name, None)


def newer(office: Office) -> Callable[[], object]:
    return BoardFile(office.home, (*STEPS, NEXT_STEP)).changes


def test_before_a_new_layout_the_old_one_is_kept(office: Office) -> None:
    office.desk.add("Kran")
    office.chosen = str(office.drive.with_name("fort"))  # Das hält den Umstieg nicht auf.
    newer(office)()
    [file] = office.files(office.own)
    assert file.endswith("-aufbau.db")
    with closing(sqlite3.connect(office.own / file)) as kept:
        assert kept.execute("PRAGMA user_version").fetchone() == (len(STEPS),)
        assert kept.execute("SELECT title FROM card").fetchall() == [("Kran",)]
    newer(office)()
    assert len(office.files(office.own)) == 1


def test_without_that_backup_the_layout_stays(office: Office) -> None:
    office.desk.add("Kran")
    office.own.write_text("kein Ordner", encoding="utf-8")
    with broken("lässt sich nichts schreiben"):
        newer(office)()
    assert office.desk.titles(Column.NEXT) == ["Kran"]


def test_an_old_backup_opens_in_a_new_office(office: Office, tmp_path: Path) -> None:
    office.desk.add("Kran")
    office.attend()
    [backup] = office.keeping.kept()
    data = snapshots.read(office.own / snapshots.file_of(backup))

    copy = BoardCopy(data, (*STEPS, NEXT_STEP))
    assert Board(copy, lambda: NOON).card("hafen", 1).card.texts.title == "Kran"
    assert office.files(tmp_path / "Officorama" / "sicherungen") == [snapshots.file_of(backup)]
    assert snapshots.read(office.own / snapshots.file_of(backup)) == data


def test_a_locked_board_is_not_waited_for_forever(office: Office) -> None:
    office.desk.add()
    with closing(sqlite3.connect(office.home / NAME, autocommit=True)) as other:
        other.execute("PRAGMA journal_mode = DELETE")
        other.execute("BEGIN EXCLUSIVE")
        assert "ist gerade gesperrt" in office.attend()


def test_changes_to_the_workflow_and_figures_come_back_after_a_loss(office: Office) -> None:
    """Was am neuen Board schon steht, bleibt, auch unter seiner Nummer."""
    number = office.desk.in_column(Column.DONE)
    numbers = office.desk.board.numbers
    before = (("Montag", 4.0),)
    draft = ReformDraft("Erste.", own="Versuche", per="Test", before=before)
    for change in ("Erste.", "Zweite."):
        numbers.propose("hafen", replace(draft, change=change), LEAD)
    [card] = numbers.unmeasured("hafen")
    numbers.record("hafen", number, Figures(card.done, held=60, messages=3))
    kept = numbers.look("hafen")
    backup = office.keeping.save(Occasion.DAILY)
    for rest in office.home.glob(f"{NAME}*"):
        rest.unlink()
    office.desk.add("Tor")
    numbers.propose("hafen", replace(draft, change="Neue."), LEAD)

    office.later(hours=1)
    assert len(office.keeping.preview("hafen", backup.name).back.reforms) == 2
    office.restore(backup.name)
    now = numbers.look("hafen")
    assert now.cards == kept.cards
    assert [(each.reform.number, each.reform.change) for each in now.reforms] == [
        (3, "Erste."),
        (2, "Zweite."),
        (1, "Neue."),
    ]
    office.later(minutes=1)
    assert office.keeping.preview("hafen", backup.name).back.reforms == ()
    office.restore(backup.name)
    assert numbers.look("hafen") == now


def test_a_backup_from_before_the_numbers_takes_nothing_away(office: Office) -> None:
    office.home.mkdir()
    with closing(sqlite3.connect(office.home / NAME)) as file:
        file.executescript("".join(STEPS[:2]) + "PRAGMA user_version = 2;")
    with closing(sqlite3.connect(office.home / NAME)) as file:
        file.execute(
            "INSERT INTO entry (office, number, at, who, what, text, before)"
            ' VALUES (\'hafen\', 0, 0, \'{"id": "du", "name": "du", "rolle": null}\','
            " 'aufs_board', '', '{}')"
        )
        file.commit()
    backup = office.keeping.save(Occasion.DAILY)
    office.desk.add()
    draft = ReformDraft("Neue.", own="Versuche", per="Test", before=(("Montag", 4.0),))
    office.desk.board.numbers.propose("hafen", draft, LEAD)
    office.restore(backup.name)
    assert len(office.desk.board.numbers.look("hafen").reforms) == 1
