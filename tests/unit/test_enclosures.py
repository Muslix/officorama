"""Anhänge an Nachrichten: wie sie heißen, wann sie gehen und was davon in der Nachricht steht."""

from datetime import timedelta
from itertools import count
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.steuerung.adapters import hook
from officorama.steuerung.adapters.enclosure_folder import EnclosureFolder
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain import enclosures
from officorama.steuerung.domain.enclosures import (
    ENCLOSURE,
    KEPT,
    MOST,
    ROOM,
    Stored,
    UnknownEnclosureError,
    name_of,
    superfluous,
    with_enclosures,
    without_enclosures,
)
from officorama.steuerung.domain.post import LONGEST_TEXT, UnknownLetterError, text_length
from tests.claude import BEGIN

PNG = b"\x89PNG\r\n\x1a\n" + bytes(20)
BEGAN = int(BEGIN.timestamp() * 1000)


class Office:
    """Alles echt: Briefkästen und Anhänge liegen in einem Ordner mit Umlaut und Leerzeichen."""

    def __init__(self, own: Path) -> None:
        self.now = BEGIN
        self.folder = own / "anhang"
        self.folders = MailboxFolders(own / "post")
        for mailbox in ("k-1", "k-2"):
            self.folders.create(mailbox, "geheim", {})
        self.own = own
        secrets = count(0xA0)
        self.steering = Steering(
            self.folders,
            EnclosureFolder(self.folder),
            lambda: self.now,
            lambda: f"{next(secrets):x}",
        )

    @property
    def kept(self) -> list[str]:
        return sorted(path.name for path in self.folder.iterdir())

    def deliver(self, mailbox: str) -> str:
        said: list[str] = []
        assert hook.deliver(str(self.own / "post" / mailbox), said.append)
        return said[0]


@pytest.fixture
def office(tmp_path: Path) -> Office:
    return Office(tmp_path / "Jörg Müller" / "Officorama")


@pytest.mark.parametrize(
    ("file", "data", "ending"),
    [
        ("Fehler.PNG", PNG, "png"),
        ("ohne Endung", PNG, "png"),
        ("foto.png", b"\xff\xd8\xff\xe0", "jpg"),
        ("a.jpeg", b"\xff\xd8\xff\xe0", "jpg"),
        ("a.gif", b"GIF89a", "gif"),
        ("a.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 ", "webp"),
        # Heißt nur wie ein Bild: Daran scheiterte die Sitzung.
        ("a.png", b"<html>", "bin"),
        ("a.webp", b"RIFF\x00\x00\x00\x00WAVE", "bin"),
        ("Protokoll vom Schloß.log", b"Zeile", "log"),
        ("archiv.tar.gz", b"\x1f\x8b", "gz"),
        ("LIESMICH", b"Zeile", "bin"),
        ("", b"Zeile", "bin"),
        ("Übung.größe", b"Zeile", "bin"),
        ("../../../Autostart/los.bat", b"Zeile", "bat"),
        ("..\\..\\los.bat/", b"Zeile", "bin"),
        ("bild.png:los.exe", b"Zeile", "exe"),
        ("notiz.txt\n", b"Zeile", "bin"),
        ("notiz.txt\x00.png", b"Zeile", "bin"),
        ("notiz.", b"Zeile", "bin"),
        ("a." + "x" * 200, b"Zeile", "bin"),
    ],
)
def test_the_name_comes_from_the_program(
    office: Office, file: str, data: bytes, ending: str
) -> None:
    name = office.steering.enclose(file, data)
    assert name == f"{BEGAN}-a0.{ending}"
    assert (office.folder / name).read_bytes() == data
    # Nirgends sonst ist etwas entstanden.
    assert sorted(path.name for path in office.own.iterdir()) == ["anhang", "post"]
    assert office.kept == [name]


@given(st.text(), st.binary())
def test_no_name_leads_out_of_the_folder(file: str, data: bytes) -> None:
    assert ENCLOSURE.fullmatch(name_of(file, data, BEGIN, "a0"))


def test_the_session_reads_the_words_and_the_full_path(office: Office) -> None:
    names = [office.steering.enclose(file, PNG) for file in ("eins.png", "zwei.png")]
    office.steering.write("k-1", "Der Kran überdeckt\ndas Menü", names)
    paths = [str(office.folder / name) for name in names]
    assert all("Jörg Müller" in path and Path(path).is_absolute() for path in paths)
    [letter] = office.folders.all()[0].letters
    assert (letter.text, letter.enclosures) == ("Der Kran überdeckt\ndas Menü", 2)
    assert office.deliver("k-1") == (
        "[Büro geheim] Der Kran überdeckt\ndas Menü\n\nAngehängt, bitte ansehen:\n"
        + "\n".join(paths)
    )


def test_a_message_can_be_just_a_picture(office: Office) -> None:
    name = office.steering.enclose("image.png", PNG)
    office.steering.write("k-1", "", [name])
    [letter] = office.folders.all()[0].letters
    assert (letter.text, letter.enclosures) == ("", 1)
    assert office.deliver("k-1") == (
        f"[Büro geheim] Angehängt, bitte ansehen:\n{office.folder / name}"
    )


def test_taken_back_the_enclosures_go_too(office: Office) -> None:
    stays, goes = (office.steering.enclose("a.png", PNG) for _ in range(2))
    office.steering.write("k-1", "bleibt", [stays])
    letter = office.steering.write("k-1", "geht", [goes])
    office.steering.withdraw("k-1", letter)
    assert office.kept == [stays]
    with pytest.raises(UnknownLetterError):  # Zweimal gedrückt.
        office.steering.withdraw("k-1", letter)
    assert office.kept == [stays]


@pytest.mark.parametrize("delivered", [False, True])
def test_who_else_got_it_can_still_look_at_it(office: Office, *, delivered: bool) -> None:
    """Eine Nachricht an alle: Der eine bekommt sie nicht mehr, der andere schon."""
    name = office.steering.enclose("a.png", PNG)
    first, second = (office.steering.write(box, "Seht her", [name]) for box in ("k-1", "k-2"))
    if delivered:
        office.deliver("k-2")
    office.steering.withdraw("k-1", first)
    assert office.kept == [name]
    if not delivered:
        office.steering.withdraw("k-2", second)
        assert office.kept == []


def test_a_message_without_its_enclosure_is_not_written(office: Office) -> None:
    name = office.steering.enclose("a.png", PNG)
    (office.folder / "notiz.txt").write_text("fremd", encoding="utf-8")
    for unknown in ("1-a.png", "notiz.txt", "../post/k-1/kennwort", "", "."):
        with pytest.raises(UnknownEnclosureError):
            office.steering.write("k-1", "Hallo", [name, unknown])
    assert office.folders.all()[0].letters == ()


def test_after_seven_days_it_is_gone(office: Office) -> None:
    old = office.steering.enclose("a.png", PNG)
    (office.folder / "notiz.txt").write_text("fremd", encoding="utf-8")
    office.now += timedelta(days=1)
    young = office.steering.enclose("b.png", PNG)
    office.now = BEGIN + KEPT
    office.steering.look(())
    assert office.kept == sorted([old, young, "notiz.txt"])
    # Nachgesehen wird stündlich.
    office.now += timedelta(minutes=59)
    office.steering.look(())
    assert old in office.kept
    office.now += timedelta(minutes=1)
    office.steering.look(())
    assert office.kept == sorted([young, "notiz.txt"])


def test_a_new_one_makes_room_for_itself(office: Office, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(enclosures, "ROOM", 2 * len(PNG))
    names: list[str] = []
    for _ in range(3):
        names.append(office.steering.enclose("a.png", PNG))
        office.now += timedelta(seconds=1)
    assert office.kept == names[1:]


def test_a_full_disk_leaves_nothing_behind(office: Office, monkeypatch: pytest.MonkeyPatch) -> None:
    def half(path: Path, data: bytes) -> int:
        with path.open("wb") as file:
            file.write(data[:4])
        raise OSError

    office.steering.enclose("a.png", PNG)
    kept = office.kept
    monkeypatch.setattr(Path, "write_bytes", half)
    with pytest.raises(OSError):  # noqa: PT011 (kein eigener Text)
        office.steering.enclose("b.png", PNG)
    assert office.kept == kept


def test_what_cannot_be_deleted_waits_for_the_next_time(office: Office) -> None:
    """Unter Windows hält ein anderes Programm die Datei offen; hier steht ein Ordner im Weg."""
    office.folder.mkdir(parents=True)
    stuck = office.folder / "1-a.png"
    stuck.mkdir()
    name = office.steering.enclose("a.png", PNG)
    assert office.kept == ["1-a.png", name]


SIZES = st.integers(0, ROOM)
AGES = st.integers(0, 9 * 24 * 3600 * 1000)


@given(st.lists(st.tuples(AGES, SIZES), max_size=12, unique_by=lambda row: row[0]))
def test_what_stays_is_young_fits_and_is_as_much_as_possible(rows: list[tuple[int, int]]) -> None:
    stored = {f"{BEGAN - age}-a0.png": (age, size) for age, size in rows}
    gone = superfluous((Stored(name, size) for name, (_, size) in stored.items()), BEGIN)
    left = sorted(row for name, row in stored.items() if name not in gone)
    week = KEPT.total_seconds() * 1000
    assert all(age <= week for age, _ in left)
    assert sum(size for _, size in left) <= ROOM
    young = sorted(row for row in stored.values() if row[0] <= week)
    assert young[: len(left)] == left, "Es geht immer das Älteste zuerst"
    if len(left) < len(young):
        assert sum(size for _, size in young[: len(left) + 1]) > ROOM


@given(
    st.text(st.characters(exclude_categories=["Cs"])).map(str.strip),
    st.lists(st.integers(1, 10**13).map(lambda at: f"C:\\Büro\\anhang\\{at}-0f.png"), max_size=5),
)
def test_text_and_enclosures_come_apart_again(text: str, paths: list[str]) -> None:
    names = tuple(path.rpartition("\\")[2] for path in paths)
    assert without_enclosures(with_enclosures(text, paths)) == (text, names)


def test_who_only_writes_like_that_has_no_enclosures() -> None:
    for text in ("Angehängt, bitte ansehen:\n", "Angehängt, bitte ansehen:\nC:\\bild.png"):
        assert without_enclosures(text) == (text, ())


def test_the_longest_message_arrives_whole_with_all_its_enclosures() -> None:
    path = "C:\\" + "x" * 257  # Länger darf ein Pfad unter Windows meist nicht sein.
    text = with_enclosures("a" * LONGEST_TEXT, [path] * MOST)
    assert text_length(text) < hook.LONGEST
