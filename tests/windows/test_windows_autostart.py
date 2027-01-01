"""Mit Windows starten: die Verknüpfung entsteht und geht wieder, in einem eigenen Ordner."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from officorama.buero.adapters.windows_autostart import (
    LINK,
    OLD_LINK,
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
SCRIPT_FROM_BEFORE = """param([string] $Desktop)
$repo = Split-Path -Parent $PSScriptRoot
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $Desktop 'Teambüro.lnk'))
$link.TargetPath = Join-Path $repo 'Teambüro starten.bat'
$link.WorkingDirectory = $repo
$link.Save()
"""


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """Der Ordner des Nutzers von vor der Umbenennung: Sein Skript legt noch „Teambüro“ an."""
    home = tmp_path / "Mein Büro & mehr"
    (home / "scripts").mkdir(parents=True)
    (home / SCRIPT).write_text(SCRIPT_FROM_BEFORE, encoding="utf-8-sig", newline="\n")
    return home


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "Autostart"
    folder.mkdir()
    return folder


def test_a_link_from_before_the_new_name_counts_and_goes_away(home: Path, folder: Path) -> None:
    autostart = WindowsAutostart(lambda: folder, home)
    autostart.turn(True)
    old = folder / OLD_LINK
    link = old.read_bytes()
    assert autostart.on()
    autostart.turn(False)
    assert (autostart.on(), old.exists()) == (False, False)
    # Nach `git pull` ist auch das Skript neu.
    shutil.copy(REPOSITORY / SCRIPT, home / SCRIPT)
    old.write_bytes(link)
    autostart.turn(True)
    assert [file.name for file in folder.iterdir()] == [LINK]
    # Wer von Hand beide hinlegte, wird auch beide los.
    old.write_bytes(link)
    autostart.turn(False)
    assert not list(folder.iterdir())


def through_windows(link: Path, line: str) -> str:
    shell = "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK);"
    seen = subprocess.run(
        ["powershell", "-NoProfile", "-Command", shell + line],
        capture_output=True,
        check=True,
        timeout=60,
        env={**os.environ, "LINK": str(link)},
    )
    return seen.stdout.decode(errors="replace").strip()


@pytest.mark.parametrize(("pulled", "name"), [(False, OLD_LINK), (True, LINK)])
def test_an_old_link_with_a_port_counts_and_keeps_it(
    home: Path, folder: Path, pulled: bool, name: str
) -> None:
    """Zu `--port` rät die README, wenn 8787 belegt ist. Der Ordner des Nutzers ist nach einem
    Update über das Büro noch der alte und erst nach `git pull` neu."""
    WindowsAutostart(lambda: folder, home).turn(True)
    old = folder / OLD_LINK
    through_windows(old, "$link.Arguments = '--port 8790'; $link.Save()")
    link = old.read_bytes()
    if pulled:
        shutil.copy(REPOSITORY / SCRIPT, home / SCRIPT)
    autostart = WindowsAutostart(lambda: folder, home)
    assert autostart.on()
    autostart.turn(False)
    assert (autostart.on(), list(folder.iterdir())) == (False, [])
    old.write_bytes(link)
    for _ in range(2):
        autostart.turn(True)
        assert autostart.on()
        assert [file.name for file in folder.iterdir()] == [name]
        assert through_windows(folder / name, "$link.Arguments") == "--port 8790"


def test_a_link_of_the_user_with_the_old_name_is_not_ours(
    home: Path, folder: Path, tmp_path: Path
) -> None:
    """Dieselbe Verknüpfung, aber von einem anderen Büro, und eine, die sich nicht lesen lässt."""
    WindowsAutostart(lambda: folder, home).turn(True)
    old, other = folder / OLD_LINK, tmp_path / "anderes"
    (other / "scripts").mkdir(parents=True)
    shutil.copy(REPOSITORY / SCRIPT, other / SCRIPT)
    autostart = WindowsAutostart(lambda: folder, other)
    for link in (old.read_bytes(), b"keine Verknuepfung"):
        old.write_bytes(link)
        assert not autostart.on()
        autostart.turn(True)
        assert {file.name for file in folder.iterdir()} == {LINK, OLD_LINK}
        autostart.turn(False)
        assert [file.name for file in folder.iterdir()] == [OLD_LINK]
        assert old.read_bytes() == link


def test_without_powershell_nothing_goes_away(
    home: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    autostart = WindowsAutostart(lambda: folder, home)
    autostart.turn(True)

    def broken(*_: object, **__: object) -> None:
        raise subprocess.TimeoutExpired("powershell", 30)

    def silent(command: tuple[str, ...], **_: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(command, 0, b"")

    def missing(*_: object, **__: object) -> None:
        raise FileNotFoundError("powershell")

    for answer in (broken, silent, missing):
        with monkeypatch.context() as patched:
            patched.setattr(subprocess, "run", answer)
            assert not autostart.on()
            autostart.turn(False)
        assert (folder / OLD_LINK).exists()
    # Einen Fehler merkt es sich nicht. Was es einmal weiß, fragt es nicht noch einmal.
    assert autostart.on()
    monkeypatch.setattr(subprocess, "run", broken)
    assert autostart.on()
    autostart.turn(False)
    assert not list(folder.iterdir())


@pytest.mark.parametrize("there", [(), (OLD_LINK,), (LINK,)])
def test_a_folder_from_before_the_new_name_never_makes_two(
    home: Path, folder: Path, there: tuple[str, ...]
) -> None:
    """Nach einem Update über das Büro bleibt der Ordner des Nutzers, wie er ist (ADR 0058)."""
    for name in there:
        (folder / name).touch()
    autostart = WindowsAutostart(lambda: folder, home)
    autostart.turn(True)
    assert autostart.on()
    assert len(list(folder.iterdir())) == 1
    autostart.turn(False)
    assert not list(folder.iterdir())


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


def test_the_folder_of_windows_is_there() -> None:
    assert startup_folder().is_dir()
