"""Mit Windows starten: die Verknüpfung entsteht und geht wieder, in einem eigenen Ordner."""

import shutil
import subprocess
from pathlib import Path

import pytest

from officorama.buero.adapters.windows_autostart import (
    LINK,
    REPOSITORY,
    WindowsAutostart,
    startup_folder,
)

pytestmark = pytest.mark.windows


def test_on_and_off_again(tmp_path: Path) -> None:
    folder = tmp_path / "Häfen & Größen"
    folder.mkdir()
    autostart = WindowsAutostart(lambda: folder)
    assert not autostart.on()
    for _ in range(2):  # Ein zweites Mal ändert nichts.
        autostart.turn(True)
        assert autostart.on()
        assert [file.name for file in folder.iterdir()] == [LINK]
    for _ in range(2):
        autostart.turn(False)
        assert not autostart.on()


SCRIPT = Path("scripts") / "verknuepfung.ps1"


def test_after_an_update_the_link_still_points_to_the_folder_of_the_user(tmp_path: Path) -> None:
    home = tmp_path / "mein-ordner"
    (home / "scripts").mkdir(parents=True)
    shutil.copy(REPOSITORY / SCRIPT, home / SCRIPT)
    folder = tmp_path / "Autostart"
    folder.mkdir()
    WindowsAutostart(lambda: folder, home).turn(True)
    look = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($args[0]);"
        "Split-Path -Leaf (Split-Path -Parent $s.TargetPath)"
    )
    seen = subprocess.run(
        ["powershell", "-NoProfile", "-Command", f"& {{{look}}}", str(folder / LINK)],
        capture_output=True,
        check=True,
        timeout=60,
    )
    assert seen.stdout.decode(errors="replace").strip() == "mein-ordner"


def test_a_link_that_cannot_be_made_is_said(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object, **__: object) -> None:
        raise subprocess.TimeoutExpired("powershell", 30)

    monkeypatch.setattr(subprocess, "run", broken)
    autostart = WindowsAutostart(lambda: tmp_path)
    with pytest.raises(OSError, match="powershell"):
        autostart.turn(True)
    assert not autostart.on()


def test_the_folder_of_windows_is_there() -> None:
    assert startup_folder().is_dir()
