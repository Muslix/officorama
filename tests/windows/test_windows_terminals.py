"""Auf einem echten Windows: `claude.cmd` mit Sonderzeichen und das Fenster einer Sitzung."""

import ctypes
import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from officorama.steuerung.adapters.order_files import OrderFiles
from officorama.steuerung.adapters.start import STAYS, cleaned, command_line
from officorama.steuerung.adapters.windows_terminals import WindowsTerminals
from officorama.steuerung.domain.launch import NoClaudeError
from tests.unit.language import german

pytestmark = pytest.mark.windows

HARD = [
    *("Größe (Übung)", "a & b | c ^ d < e > f", "100 %PATH% %cd%", 'sagt "ja"', "C:\\a b\\", "!x!"),
    *("", 'C:\\a\\"b', "a; b", "'", "`$x`"),
]
"""Alles, was in einem Pfad, einem Namen oder der Einweisung stehen könnte, und mehr."""


@pytest.fixture
def claude(tmp_path: Path) -> Path:
    """Wie `npm` es anlegt: eine `.cmd`, die alles weiterreicht."""
    script = tmp_path / "claude.py"
    script.write_text(
        "import json, os, sys\n"
        "seen = [sys.argv[1:], os.getcwd(), sorted(os.environ)]\n"
        "open(os.environ['GESEHEN'], 'w', encoding='utf-8').write(json.dumps(seen))\n",
        encoding="utf-8",
    )
    program = tmp_path / "Programme & mehr" / "claude.cmd"
    program.parent.mkdir()
    program.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="mbcs")
    return program


def test_claude_cmd_gets_every_sign_as_it_is(claude: Path, tmp_path: Path) -> None:
    seen = tmp_path / "gesehen.json"
    done = subprocess.run(
        command_line(str(claude), HARD),
        env=os.environ | {"GESEHEN": str(seen)},
        capture_output=True,
        timeout=30,
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(seen.read_text(encoding="utf-8"))[0] == HARD


def test_the_script_runs_claude_cmd_in_a_folder_with_a_hard_name(
    claude: Path, tmp_path: Path
) -> None:
    seen, project = tmp_path / "gesehen.json", tmp_path / "Übung & Spaß; 100 %"
    project.mkdir()
    (tmp_path / "post" / "k-1").mkdir(parents=True)
    orders = OrderFiles(tmp_path / "post", tmp_path / "start", german)
    command = orders.write("k-1", str(claude), HARD, str(project), "0a-1")
    more = {"GESEHEN": str(seen), "CLAUDECODE": "1", "CLAUDE_CODE_ENTRYPOINT": "cli"}
    done = subprocess.run(command, env=os.environ | more, capture_output=True, timeout=30)
    assert done.returncode == 0, done.stderr
    arguments, folder, environment = json.loads(seen.read_text(encoding="utf-8"))
    assert arguments == HARD
    assert Path(folder) == project
    assert not [name for name in environment if name.startswith(("CLAUDECODE", "CLAUDE_CODE_"))]
    assert not orders.is_running("0a-1")


def test_without_windows_terminal_a_console_opens_that_everybody_sees(tmp_path: Path) -> None:
    seen, script = tmp_path / "gesehen.txt", tmp_path / "skript.py"
    script.write_text(
        "import ctypes, sys, time\n"
        "window = ctypes.WinDLL('kernel32').GetConsoleWindow()\n"
        f"open({str(seen)!r}, 'w').write(f'{{window}} {{sys.argv[1]}}')\n"
        "time.sleep(3)\n",
        encoding="utf-8",
    )
    WindowsTerminals().open_console([sys.executable, str(script)])
    end = time.monotonic() + 10
    while not (seen.exists() and seen.read_text()):
        assert time.monotonic() < end, "Die Konsole ging nicht auf"
        time.sleep(0.1)
    window, stays = seen.read_text().split()
    assert int(window)
    assert stays == STAYS


def test_the_lock_holds_while_the_window_is_open(tmp_path: Path) -> None:
    (tmp_path / "post" / "k-1").mkdir(parents=True)
    orders = OrderFiles(tmp_path / "post", tmp_path / "start", german)
    waits = ["-c", "import sys; print('da', flush=True); sys.stdin.read()"]
    command = orders.write("k-1", sys.executable, waits, str(tmp_path), "0a-1")
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as window:
        assert window.stdout
        assert window.stdout.read(2) == b"da"
        assert orders.is_running("0a-1")
        second = subprocess.run(command, capture_output=True, timeout=30)
        assert second.returncode == 1
    assert not orders.is_running("0a-1")


def test_claude_is_found_where_it_was_installed(
    claude: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(claude.parent))
    assert WindowsTerminals().claude().casefold() == str(claude).casefold()
    # Ein leerer Ordner: Auf manchem PC gilt auch `claude.py` als Programm.
    (empty := tmp_path / "leer").mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setenv("USERPROFILE", str(empty))
    with pytest.raises(NoClaudeError):
        WindowsTerminals().claude()


def on_screen() -> bool:
    """Der Runner auf dem PC hat einen eigenen, unsichtbaren Desktop. Eine neue Konsole übernimmt
    Windows Terminal, und das öffnet sie auf dem sichtbaren, wo sie von hier aus niemand findet."""
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user.GetThreadDesktop.restype = ctypes.c_void_p
    name = ctypes.create_unicode_buffer(64)
    desktop = ctypes.c_void_p(user.GetThreadDesktop(kernel.GetCurrentThreadId()))
    user.GetUserObjectInformationW(desktop, 2, name, ctypes.sizeof(name), None)  # 2: sein Name
    return name.value == "Default"


@pytest.fixture
def session() -> Iterator[subprocess.Popen[bytes]]:
    """Ein Prozess in einem eigenen Konsolenfenster."""
    if not on_screen():
        pytest.skip("braucht den sichtbaren Desktop: scripts/ci.sh windows von Hand")
    code = "import time; time.sleep(120)"
    process = subprocess.Popen(
        [sys.executable, "-c", code],
        creationflags=subprocess.CREATE_NEW_CONSOLE,
        env=cleaned(os.environ),
    )
    yield process
    process.kill()
    process.wait()


def test_the_window_of_a_session_is_found_and_comes_to_the_front(
    session: subprocess.Popen[bytes],
) -> None:
    terminals = WindowsTerminals()
    end = time.monotonic() + 30
    while not (found := terminals.windows({session.pid})):
        assert time.monotonic() < end, "Das Fenster der Konsole war nicht zu finden"
        time.sleep(0.2)
    assert set(found) == {session.pid}
    terminals.bring_to_front(found[session.pid])


def test_a_process_that_is_gone_has_no_window() -> None:
    assert WindowsTerminals().windows({2**31 - 5}) == {}
