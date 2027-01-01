"""Auf einem echten Windows: Doppelklick, eigenes Fenster, Beenden, Verknüpfung."""

import ctypes
import http.client
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import psutil
import pytest

from officorama.programm.adapters.local_port import claim, is_open
from officorama.programm.adapters.windows_desktop import WindowsDesktop
from officorama.programm.domain.window import KNOWN

pytestmark = pytest.mark.windows

REPO = Path(__file__).parents[2]
HOST = "127.0.0.1"
CLOSE = 0x10


def eventually(what: str, happened: Callable[[], bool], seconds: float = 60) -> None:
    end = time.monotonic() + seconds
    while not happened():
        assert time.monotonic() < end, f"Nach {seconds} Sekunden noch nicht: {what}"
        time.sleep(0.2)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """Das Repo wie frisch geholt, in einem Ordner, dessen Name alles hat, was stören kann."""
    left_out = shutil.ignore_patterns(".git", ".venv", "test-results", "__pycache__", ".*_cache")
    return Path(shutil.copytree(REPO, tmp_path / "Übung & Spaß" / "Mein Büro", ignore=left_out))


@pytest.fixture
def pc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Umgebung wie beim Doppelklick, nur schreibt das Programm in einen eigenen Ordner."""
    cache = subprocess.run(["uv", "cache", "dir"], capture_output=True, text=True, check=True)
    monkeypatch.setenv("UV_CACHE_DIR", cache.stdout.strip())
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Lokal"))
    for name in ("VIRTUAL_ENV", "PYTHONUTF8"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path / "Lokal" / "Officorama"


@pytest.fixture
def desktop() -> Iterator[WindowsDesktop]:
    desktop = WindowsDesktop()
    assert not desktop.windows(), "Bitte zuerst das eigene Büro schließen"
    yield desktop
    for window in desktop.windows():
        ctypes.WinDLL("user32").PostMessageW(ctypes.c_void_p(window), CLOSE, None, None)


@pytest.fixture
def port() -> int:
    with socket.create_server((HOST, 0)) as probe:
        return int(probe.getsockname()[1])


def running(folder: Path, port: int) -> set[int]:
    """Alle Prozesse des Büros. Python startet sich aus der `.venv` ein zweites Mal."""
    found: set[int] = set()
    for process in psutil.process_iter(["exe", "cmdline"]):
        command = " ".join(process.info["cmdline"] or [])
        from_here = str(folder) in (process.info["exe"] or "")
        if from_here or ("officorama" in command and str(port) in command):
            found.add(process.pid)
    return found


def press_the_button(port: int) -> int:
    connection = http.client.HTTPConnection(HOST, port, timeout=10)
    connection.request("GET", "/")
    page = connection.getresponse().read().decode()
    token = page.split('name="kennzeichen" content="')[1].split('"')[0]
    headers = {"Origin": f"http://{HOST}:{port}", "X-Officorama-Kennzeichen": token}
    connection.request("POST", "/api/beenden", headers=headers)
    return connection.getresponse().status


@pytest.mark.parametrize("name", ["Officorama starten.bat", "Teambüro starten.bat"])
def test_a_double_click_brings_the_office_and_the_button_leaves_nothing_behind(
    folder: Path, pc: Path, desktop: WindowsDesktop, port: int, tmp_path: Path, name: str
) -> None:
    """Auch über den Namen von früher: Dorthin zeigen alte Verknüpfungen (ADR 0085)."""
    start = folder / name
    output = tmp_path / "ausgabe.txt"
    with output.open("wb") as file:
        first = subprocess.run(
            [start, "--port", str(port)],
            stdin=subprocess.DEVNULL,
            stdout=file,
            stderr=subprocess.STDOUT,
            timeout=300,
        )
    assert first.returncode == 0, output.read_text(errors="replace")
    log = pc / "programm.log"
    eventually("das Büro antwortet", lambda: is_open(HOST, port))
    eventually("das Fenster ist da", lambda: len(desktop.windows()) == 1)
    office = running(folder, port)
    assert office

    # Dasselbe wie ein Doppelklick im Explorer.
    os.startfile(start, arguments=f"--port {port}", show_cmd=7)  # noqa: S606
    eventually(
        "der zweite Start hat das erste Büro gefunden",
        lambda: "nur das Fenster kommt" in log.read_text(encoding="utf-8"),
    )
    eventually("der zweite Start ist fertig", lambda: running(folder, port) == office)
    assert len(desktop.windows()) == 1
    assert log.read_text(encoding="utf-8").count("Fenster geöffnet mit") == 1

    assert press_the_button(port) == 204
    eventually("alle Prozesse sind weg", lambda: not running(folder, port), 20)
    free = claim(HOST, port)
    assert free
    free.close()
    written = log.read_text(encoding="utf-8")
    assert "Büro geschlossen" in written
    assert "Traceback" not in written, written


@pytest.mark.parametrize("name", ["Officorama", "Teambuero"])
def test_the_starter_opens_the_version_in_force(
    folder: Path, pc: Path, desktop: WindowsDesktop, port: int, tmp_path: Path, name: str
) -> None:
    """Wie nach einem Update: Der Ordner des Nutzers hat nicht einmal eine `.venv`. Wer das Programm
    schon vor der Umbenennung hatte, bleibt in seinem Datenordner (ADR 0085)."""
    pc = pc.with_name(name)
    version = pc / "fassungen" / "v0.99.0"
    shutil.copytree(folder, version)
    command = ["uv", "sync", "--locked", "--no-dev"]
    subprocess.run(command, cwd=version, capture_output=True, check=True, timeout=300)
    pointer = f"v0.99.0\r\n{version}\r\n"
    (pc / "fassung.txt").write_text(pointer, encoding="utf-8", newline="")
    start = folder / "Officorama starten.bat"
    subprocess.run([start, "--port", str(port)], check=True, timeout=60)
    eventually("das Büro antwortet", lambda: is_open(HOST, port))
    assert not (folder / ".venv").exists()
    assert [each.name for each in pc.parent.iterdir()] == [name]
    assert press_the_button(port) == 204
    eventually("alle Prozesse sind weg", lambda: not running(version, port), 20)


@pytest.mark.parametrize("name", ["Officorama", "Teambuero"])
@pytest.mark.parametrize(
    ("chosen", "said"),
    [("de", "Es fehlt das Programm uv."), ("en", "The program uv is missing.")],
)
def test_without_uv_the_starter_says_so_in_the_chosen_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, chosen: str, said: str, name: str
) -> None:
    own = tmp_path / "Lokal" / name
    own.mkdir(parents=True)
    settings = json.dumps({"sprache": chosen})
    (own / "einstellungen.json").write_text(settings, encoding="utf-8", newline="\n")
    system = Path(os.environ["SYSTEMROOT"]) / "System32"
    monkeypatch.setenv("PATH", f"{system};{system / 'WindowsPowerShell' / 'v1.0'}")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Lokal"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    folder = tmp_path / "Übung & Spaß"
    folder.mkdir()
    start = Path(shutil.copy(REPO / "Officorama starten.bat", folder))
    ended = subprocess.run([start], stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    assert ended.returncode == 1
    output = ended.stdout.decode("ascii", errors="replace")
    assert said in output
    assert "winget install astral-sh.uv" in output


def test_only_real_browsers_are_found() -> None:
    desktop = WindowsDesktop()
    # Welcher da ist, hängt vom PC ab. Ohne einen von beiden hat das Büro kein eigenes Fenster.
    installed = {each.program: desktop.find(each.program) for each in KNOWN}
    found = {program: path for program, path in installed.items() if path}
    assert found
    assert all(path.name.casefold() == program for program, path in found.items())
    assert desktop.find("gibt-es-nicht.exe") is None
    assert isinstance(desktop.default_browser(), str)


def test_a_message_stays_until_somebody_closes_it() -> None:
    user = ctypes.WinDLL("user32")
    user.FindWindowW.restype = ctypes.c_void_p
    find = lambda: user.FindWindowW("#32770", "Officorama")  # noqa: E731
    message = threading.Thread(target=WindowsDesktop().complain, args=("Größe: ä & ß",))
    message.start()
    eventually("die Meldung ist zu sehen", lambda: bool(find()), 10)
    user.PostMessageW(ctypes.c_void_p(find()), CLOSE, None, None)
    message.join(10)
    assert not message.is_alive()


def powershell(*arguments: str) -> str:
    command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *arguments]
    result = subprocess.run(command, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    return result.stdout.decode(errors="replace")


def link_from_before(path: Path, home: Path, arguments: str = "") -> bytes:
    """Eine Verknüpfung, wie sie das Skript vor dem neuen Namen anlegte."""
    powershell(
        "-Command",
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{path}');"
        f"$s.TargetPath = '{home / 'Teambüro starten.bat'}'; $s.WorkingDirectory = '{home}';"
        f"$s.Arguments = '{arguments}'; $s.Save()",
    )
    return path.read_bytes()


def test_the_shortcut_is_only_where_the_user_wants_it(folder: Path, tmp_path: Path) -> None:
    desk, login = tmp_path / "Schreibtisch für mich", tmp_path / "Autostart"
    desk.mkdir()
    login.mkdir()
    script = str(folder / "scripts" / "verknuepfung.ps1")
    places = ["-Desktop", str(desk), "-Anmeldung", str(login)]
    for _ in range(2):
        powershell("-File", script, *places)
        assert [path.name for path in desk.iterdir()] == ["Officorama.lnk"]
        assert not list(login.iterdir())
        # Beim zweiten Mal liegt noch eine von früher daneben: Die neue ersetzt sie.
        link_from_before(desk / "Teambüro.lnk", folder)
    powershell("-File", script, *places, "-Autostart")
    shortcut = login / "Officorama.lnk"
    assert shortcut.exists()
    seen = powershell(
        "-Command",
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{shortcut}');"
        "Test-Path -LiteralPath $s.TargetPath; Test-Path -LiteralPath $s.WorkingDirectory;"
        "Test-Path -LiteralPath $s.IconLocation.Split(',')[0];"
        "(Split-Path -Leaf $s.TargetPath) -eq 'Officorama starten.bat'",
    )
    assert seen.split() == ["True"] * 4


def test_a_new_shortcut_keeps_the_port_of_the_old_one(folder: Path, tmp_path: Path) -> None:
    """Die README rät zu `--port` in der Verknüpfung, wenn 8787 belegt ist."""
    desk = tmp_path / "Schreibtisch"
    desk.mkdir()
    link_from_before(desk / "Teambüro.lnk", folder, "--port 9000")
    for _ in range(2):  # Beim zweiten Mal gibt es die alte nicht mehr. Der Port bleibt trotzdem.
        powershell("-File", str(folder / "scripts" / "verknuepfung.ps1"), "-Desktop", str(desk))
        assert [path.name for path in desk.iterdir()] == ["Officorama.lnk"]
        seen = powershell(
            "-Command",
            "(New-Object -ComObject WScript.Shell)"
            f".CreateShortcut('{desk / 'Officorama.lnk'}').Arguments",
        )
        assert seen.strip() == "--port 9000"


@pytest.mark.parametrize("arguments", ["", "--port 9000"])
def test_a_shortcut_with_the_old_name_to_somewhere_else_stays(
    folder: Path, tmp_path: Path, arguments: str
) -> None:
    desk = tmp_path / "Schreibtisch"
    desk.mkdir()
    old = desk / "Teambüro.lnk"
    mine = link_from_before(old, tmp_path, arguments)
    powershell("-File", str(folder / "scripts" / "verknuepfung.ps1"), "-Desktop", str(desk))
    assert old.read_bytes() == mine
    assert (desk / "Officorama.lnk").exists()
