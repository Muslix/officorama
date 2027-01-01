"""Büros eröffnen, umbenennen und schließen: was mit den Ordnern gilt, ohne den Browser."""

import json
import os
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest

from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_folders import SHOWN, OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.domain.offices import (
    WALLS,
    FolderRefusedError,
    UnknownOfficeError,
    closed,
    folder_from,
    free_wall,
    office_of,
    opened,
    renamed,
)
from officorama.buero.domain.readings import Office, Offices, WallColour
from officorama.buero.ports.sources import SourceError
from officorama.shared.office import office_id
from officorama.sitzungen.domain.places import Place
from tests.unit.proposing import proposing

NOW = datetime(2026, 12, 28, 9, tzinfo=UTC)


def hang(*folders: str) -> Offices:
    offices: Offices = ()
    for folder in folders:
        offices, _ = opened(offices, Office(office_id(folder), folder[3:], folder))
    return offices


@pytest.mark.parametrize(
    "spelling",
    ["e:\\häfen\\MEIN HAFEN", "E:/Häfen/Mein Hafen/", "E:\\Häfen\\.\\Mein Hafen\\\\"],
)
def test_the_same_folder_in_another_spelling_is_the_same_office(spelling: str) -> None:
    before = hang("E:\\Häfen\\Mein Hafen")
    after, office = opened(before, Office(office_id(spelling), "Anders", spelling))
    assert after == before
    assert office == before[0]


def test_a_folder_inside_a_folder_is_an_office_of_its_own() -> None:
    offices = hang("D:\\Projekte", "D:\\Projekte\\Hafen", "D:\\Projekte\\Hafen 2")
    assert len(offices) == 3

    def owner(folder: str) -> str | None:
        office = office_of(folder, offices)
        return office and office.folder

    assert owner("d:\\projekte\\hafen\\src") == "D:\\Projekte\\Hafen"
    assert owner("D:\\Projekte\\Hafen 2") == "D:\\Projekte\\Hafen 2"
    assert owner("D:\\Projekte\\Hafen 3") == "D:\\Projekte"
    assert owner("D:\\Anderes") is None


def test_a_new_office_takes_a_wall_nobody_has() -> None:
    offices = hang(*(f"D:\\{number}" for number in range(6)))
    assert [office.wall for office in offices] == list(WALLS)
    assert set(WALLS) == set(WallColour)
    left = closed(offices, offices[2].id)
    assert opened(left, Office("neu", "Neu", "D:\\Neu"))[1].wall == offices[2].wall
    assert free_wall([*WALLS, WALLS[0]]) == WALLS[1]


def test_an_office_is_renamed_and_closed() -> None:
    offices = hang("D:\\Hafen", "D:\\Turm")
    hafen, turm = offices
    [other, same] = renamed(offices, hafen.id, "Unser Hafen")
    assert (other.name, other.folder, same) == ("Unser Hafen", "D:\\Hafen", turm)
    assert renamed((other, same), hafen.id, "")[0].name == "Hafen"
    assert closed(offices, hafen.id) == (turm,)
    for change in (lambda: closed(offices, "fremd"), lambda: renamed(offices, "fremd", "x")):
        with pytest.raises(UnknownOfficeError):
            change()


def test_a_pasted_path_loses_its_quotes() -> None:
    assert folder_from(' "E:\\Häfen\\Mein Hafen" \n') == "E:\\Häfen\\Mein Hafen"


@pytest.mark.parametrize("folder", ["\\\\wsl$\\Ubuntu\\home", "//WSL.localhost/Debian/srv"])
def test_a_folder_of_wsl_is_refused(folder: str) -> None:
    with pytest.raises(FolderRefusedError, match="WSL"):
        folder_from(folder)


class HungDrive:
    """Ein Netzlaufwerk, dessen Server fort ist: Die Frage nach `folder` bleibt stehen."""

    def __init__(self, folder: str) -> None:
        self.folder = folder
        self.back = Event()
        self.asked = 0

    def __call__(self, folder: str) -> bool:
        if folder == self.folder:
            self.asked += 1
            self.back.wait(10)
        return True


def test_a_drive_that_does_not_answer_is_not_there_and_holds_nobody_up() -> None:
    drive = HungDrive("Z:\\Fern")
    folders = Folders(patience=0.05, look=drive)
    for _ in range(3):
        assert folders.there(["Z:\\Fern", "D:\\Nah"]) == {"D:\\Nah"}
    assert drive.asked == 1  # Es wartet nur ein Thread.
    drive.back.set()
    assert Folders(patience=5, look=drive).there(["Z:\\Fern"]) == {"Z:\\Fern"}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(tmp_path / "eigenes")


type Attach = Callable[..., OfficeFolders]


@pytest.fixture
def attach(settings: Settings) -> Attach:
    def make(*places: Place, folders: Folders | None = None) -> OfficeFolders:
        return OfficeFolders(settings, folders or Folders(), proposing(), lambda: places, None)

    return make


def test_a_folder_with_umlauts_and_blanks_becomes_an_office(
    attach: Attach, settings: Settings, tmp_path: Path
) -> None:
    folder = tmp_path / "Häfen & Größen" / "Mein schöner Hafen"
    folder.mkdir(parents=True)
    offices = attach()
    assert offices.dialog is None
    identifier = offices.open(f"{folder}{os.sep}")
    [office] = settings.offices()
    assert (office.id, office.name, office.folder) == (identifier, folder.name, str(folder))
    assert offices.open(str(folder)) == identifier
    assert len(settings.offices()) == 1
    assert list(folder.iterdir()) == []  # Im Projekt entsteht nichts.

    offices.rename(identifier, "Hafen Süd")
    [office] = Settings(tmp_path / "eigenes").offices()  # wie nach einem Neustart
    assert office.name == "Hafen Süd"
    offices.close(identifier)
    assert settings.offices() == ()
    assert folder.is_dir()


def test_a_missing_folder_is_refused_with_its_path(attach: Attach, tmp_path: Path) -> None:
    file = tmp_path / "datei.txt"
    file.touch()
    for folder in (tmp_path / "gibt es nicht", file):
        with pytest.raises(FolderRefusedError, match=re.escape(str(folder))):
            attach().open(str(folder))


@pytest.mark.parametrize("folder", ["", "Mein Spiel", "../Spiel"])
def test_half_a_path_is_refused(attach: Attach, folder: str) -> None:
    with pytest.raises(FolderRefusedError, match="kein ganzer Pfad"):
        attach().open(folder)


def test_an_office_whose_drive_is_gone_is_still_the_same(attach: Attach, tmp_path: Path) -> None:
    folder = tmp_path / "Netz"
    folder.mkdir()
    office = attach().open(str(folder))
    folder.rmdir()
    assert attach().open(str(folder)) == office


def test_settings_nobody_understands_stay_as_they_are(
    attach: Attach, settings: Settings, tmp_path: Path
) -> None:
    folder = tmp_path / "Hafen"
    folder.mkdir()
    office = attach().open(str(folder))
    file = tmp_path / "eigenes" / "einstellungen.json"
    file.write_text('{"bueros": [', encoding="utf-8")
    offices = attach()
    for change in (
        lambda: offices.open(str(folder)),
        lambda: offices.rename(office, "Neu"),
        lambda: offices.close(office),
    ):
        with pytest.raises(SourceError):
            change()
    assert file.read_text(encoding="utf-8") == '{"bueros": ['
    file.write_text(json.dumps({"bueros": []}), encoding="utf-8")
    assert settings.offices() == ()


def test_folders_without_an_office_are_offered(attach: Attach, tmp_path: Path) -> None:
    known = tmp_path / "Bekannt"
    (known / "Unterordner").mkdir(parents=True)
    fresh = [tmp_path / f"Neu {number}" for number in range(SHOWN + 2)]
    for folder in fresh:
        folder.mkdir()
    listed = [known, known / "Unterordner", tmp_path / "Gelöscht", *fresh]
    places = [Place(str(folder), NOW - timedelta(hours=n)) for n, folder in enumerate(listed)]
    offices = attach(*places)
    offices.open(str(known))
    assert [place.folder for place in offices.recent()] == [str(path) for path in fresh[:SHOWN]]
