"""Läuft nur auf dem PC: Büros in echten Ordnern von Windows."""

import string
import time
from pathlib import Path

import pytest

from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.domain.offices import FolderRefusedError
from tests.unit.proposing import proposing

pytestmark = pytest.mark.windows


@pytest.fixture
def offices(tmp_path: Path) -> OfficeFolders:
    return OfficeFolders(Settings(tmp_path / "eigenes"), Folders(), proposing(), lambda: (), None)


def test_another_spelling_opens_the_same_office(offices: OfficeFolders, tmp_path: Path) -> None:
    folder = tmp_path / "Häfen & Größen"
    folder.mkdir()
    office = offices.open(str(folder))
    for spelling in (str(folder).lower(), folder.as_posix().upper(), f"{folder}\\", f"{folder}\\."):
        assert offices.open(spelling) == office
    assert len(Settings(tmp_path / "eigenes").offices()) == 1


def test_a_missing_drive_or_server_is_refused_soon(offices: OfficeFolders) -> None:
    free = next(letter for letter in reversed(string.ascii_uppercase) if not _exists(letter))
    for folder in (f"{free}:\\Mein Spiel", "\\\\192.0.2.1\\Freigabe\\Mein Spiel"):
        began = time.monotonic()
        with pytest.raises(FolderRefusedError, match="Laufwerk"):
            offices.open(folder)
        assert time.monotonic() - began < 5


def _exists(letter: str) -> bool:
    return Path(f"{letter}:\\").exists()
