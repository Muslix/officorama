"""Der Doppelklick: eigenes Fenster, nie ein zweites Büro."""

import http.server
import logging
import re
import socket
import struct
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from officorama.fassung.adapters.switch import POINTER
from officorama.main import STATIC
from officorama.programm.adapters.local_port import claim, is_open
from officorama.programm.adapters.log_file import keep_log
from officorama.programm.application.window import PATIENCE, Window
from officorama.programm.domain.window import TITLE, is_ours
from officorama.shared.language import Language
from officorama.shared.pointer import CHECKOUT, FOLDER, NAME, PACKAGES
from tests.unit.desktop import BRAVE, CHROME, EDGE, FakeDesktop

REPO = Path(__file__).parents[2]
ADDRESS = "http://127.0.0.1:8787/"
APP = f"--app={ADDRESS}"


@pytest.mark.parametrize(
    ("default", "installed", "started"),
    [
        ("MSEdgeHTM", [EDGE, BRAVE], EDGE),
        ("BraveHTML.X7", [EDGE, BRAVE], BRAVE),
        ("ChromeHTML", [EDGE, BRAVE], EDGE),
        ("", [BRAVE], BRAVE),
        ("BraveHTML", [EDGE], EDGE),
        ("ChromeHTML", [EDGE, BRAVE, CHROME], CHROME),
        ("FirefoxURL-308046B0AF4A39CB", [CHROME], CHROME),
        ("FirefoxURL-308046B0AF4A39CB", [EDGE, CHROME], EDGE),
    ],
)
def test_the_window_opens_in_the_browser_the_user_prefers(
    default: str, installed: list[Path], started: Path
) -> None:
    desktop = FakeDesktop(default=default, installed=installed)
    Window(desktop, ADDRESS).open()
    assert desktop.done == [("run", started, APP)]


def test_a_browser_that_does_not_start_is_no_reason_to_show_nothing() -> None:
    desktop = FakeDesktop(installed=[EDGE, BRAVE], broken=[EDGE])
    Window(desktop, ADDRESS).open()
    assert desktop.done == [("run", BRAVE, APP)]
    desktop = FakeDesktop(installed=[EDGE], broken=[EDGE])
    Window(desktop, ADDRESS).open()
    assert desktop.done == [("tab", ADDRESS)]


def test_the_second_start_only_brings_the_window() -> None:
    desktop = FakeDesktop(open_window=True)
    assert Window(desktop, ADDRESS).visit(lambda: True)
    assert desktop.done == [("front",)]
    desktop = FakeDesktop()
    assert Window(desktop, ADDRESS).visit(lambda: True)
    assert desktop.done == [("front",), ("run", EDGE, APP)]


def test_two_quick_clicks_open_one_window() -> None:
    desktop = FakeDesktop()
    answers = iter([False, False, True])
    assert Window(desktop, ADDRESS, sleep=lambda _: None).visit(lambda: next(answers))
    assert desktop.done == []


def test_somebody_else_on_the_port_is_given_up_on() -> None:
    desktop = FakeDesktop()
    pauses: list[float] = []
    assert not Window(desktop, ADDRESS, sleep=pauses.append).visit(lambda: False)
    assert (len(pauses), desktop.done) == (PATIENCE, [])


@pytest.mark.parametrize(
    ("title", "ours"),
    [
        ("Officorama", True),
        ("● 2 warten auf dich · Officorama", True),
        ("Officorama - Brave", False),
        ("Officorama und 3 weitere Seiten - Persönlich – Microsoft Edge", False),
        ("Teambüro", True),  # Von vor der Umbenennung (ADR 0085), noch nicht neu geladen.
        ("● 2 warten auf dich · Teambüro", True),
        ("Teambüro - Brave", False),
        ("Büro geschlossen", False),
        ("MeinOfficorama", False),
    ],
)
def test_only_the_own_window_comes_to_the_front(title: str, ours: bool) -> None:
    assert is_ours(title) is ours


def test_the_page_has_the_name_the_window_is_found_by() -> None:
    assert f"<title>{TITLE}</title>" in (STATIC / "index.html").read_text(encoding="utf-8")


def test_only_one_gets_the_port() -> None:
    first = claim("127.0.0.1", 0)
    assert first
    with first:
        port: int = first.getsockname()[1]
        assert claim("127.0.0.1", port) is None
        assert not is_open("127.0.0.1", port)  # belegt, aber es antwortet noch niemand
    again = claim("127.0.0.1", port)
    assert again
    again.close()


def test_an_address_that_does_not_exist_is_an_error() -> None:
    with pytest.raises(OSError, match=r"(?i)address|adresse"):
        claim("192.0.2.1", 0)


@pytest.fixture
def stranger() -> Iterator[tuple[int, list[bytes]]]:
    """Ein fremdes Programm auf dem Port, das mit dem antwortet, was der Test hineinlegt."""
    answer: list[bytes] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.wfile.write(answer[0])

        def log_message(self, format: str, *args: object) -> None: ...

    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        yield server.server_port, answer
        server.shutdown()
        thread.join()


@pytest.mark.parametrize(
    ("answer", "ours"),
    [
        (b'HTTP/1.0 200 OK\r\n\r\n{"status":"ok","programm":"teambuero"}', True),
        # So antwortet eine spätere Fassung, und zu dieser geht es zurück (ADR 0088).
        (b'HTTP/1.0 200 OK\r\n\r\n{"status":"ok","programm":"officorama"}', True),
        (b'HTTP/1.0 200 OK\r\n\r\n{"status":"ok"}', False),
        (b"HTTP/1.0 200 OK\r\n\r\n<html>", False),
        (b"HTTP/1.0 200 OK\r\n\r\n\xff", False),
        (b"SSH-2.0\r\n", False),
    ],
)
def test_only_an_officorama_counts_as_open(
    stranger: tuple[int, list[bytes]], answer: bytes, ours: bool
) -> None:
    port, answers = stranger
    answers.append(answer)
    assert is_open("127.0.0.1", port) is ours


def test_somebody_who_never_answers_does_not_hold_us_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("officorama.programm.adapters.local_port.SHORT", 0.05)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        assert not is_open("127.0.0.1", silent.getsockname()[1])


def test_the_log_never_takes_more_than_five_megabytes(tmp_path: Path) -> None:
    root = logging.getLogger()
    level = root.level
    handler = keep_log(tmp_path / "Officorama")
    try:
        for _ in range(130):
            logging.getLogger("officorama.test").info("ä" * 50_000)
    finally:
        root.removeHandler(handler)
        root.setLevel(level)
        handler.close()
    files = sorted((tmp_path / "Officorama").iterdir())
    assert [file.name for file in files] == ["programm.log", "programm.log.1"]
    assert 2_400_000 < sum(file.stat().st_size for file in files) <= 5_000_000
    assert re.match(
        r"\d{4}-\d\d-\d\d [\d:,]+ INFO officorama\.test: ää", files[0].read_text(encoding="utf-8")
    )


def test_windows_can_read_the_files_it_starts_with() -> None:
    """`cmd` liest in der Zeichentabelle des PCs, Windows PowerShell 5.1 braucht ein BOM."""
    start = (REPO / "Officorama starten.bat").read_bytes()
    assert start.isascii()
    assert start.count(b"\n") == start.count(b"\r\n")
    shortcut = (REPO / "scripts" / "verknuepfung.ps1").read_bytes()
    assert shortcut.startswith(b"\xef\xbb\xbf")
    assert "'Officorama starten.bat'" in shortcut.decode("utf-8-sig")


def test_the_starter_of_before_only_passes_on() -> None:
    """Verknüpfung und Autostart von früher zeigen auf sie (ADR 0085)."""
    old = (REPO / "Teambüro starten.bat").read_bytes()
    assert old.isascii()
    assert old.count(b"\n") == old.count(b"\r\n")
    lines = [each for each in old.decode().splitlines() if not each.startswith("rem ")]
    assert lines == ["@echo off", '"%~dp0Officorama starten.bat" %*']


def test_the_starter_reads_the_file_the_switch_writes() -> None:
    start = (REPO / "Officorama starten.bat").read_text(encoding="ascii")
    pointer = f"%DATEN%\\{NAME}"
    assert f'if exist "{pointer}" set /p FASSUNG=<"{pointer}"' in start
    assert f"%DATEN%\\{FOLDER}\\%FASSUNG%" in start
    assert (POINTER, CHECKOUT) == (NAME, "-")


def test_the_starter_stays_in_the_folder_of_before() -> None:
    """Dieselbe Regel wie in `own_folder` (ADR 0085). Ob `cmd` sie so liest, prüft
    `tests/windows`."""
    start = (REPO / "Officorama starten.bat").read_text(encoding="ascii")
    assert (
        'set "DATEN=%LOCALAPPDATA%\\Officorama"\n'
        'if exist "%LOCALAPPDATA%\\Teambuero\\" set "DATEN=%LOCALAPPDATA%\\Teambuero"\n'
    ) in start
    # Sonst steht der Ordner nirgends.
    assert (start.count("\\Officorama"), start.count("\\Teambuero")) == (1, 2)


def test_the_starter_starts_the_package_the_version_has() -> None:
    """Nach dem Zurückgehen gilt eine Fassung, die `officorama` nicht kennt (ADR 0088)."""
    lines = (REPO / "Officorama starten.bat").read_text(encoding="ascii").splitlines()
    new, old = PACKAGES
    begin = lines.index(f'set "PAKET={new}"')
    assert lines[begin + 1] == (f'if not exist "%ORDNER%\\src\\{new}\\main.py" set "PAKET={old}"')
    assert "-m %PAKET% start --fenster %*" in lines[begin + 2]


def test_the_starter_speaks_both_languages() -> None:
    """Auf Deutsch Wort für Wort, was sie immer sagte. Ob sie läuft, prüft `tests/windows`."""
    start = (REPO / "Officorama starten.bat").read_text(encoding="ascii")
    lines = start.splitlines()
    spoken = {
        language: re.findall(rf'^if "%SPRACHE%"=="{language}" echo (.+)$', start, re.MULTILINE)
        for language in Language
    }
    assert spoken[Language.GERMAN] == [
        "Das Programm wird eingerichtet, das dauert beim ersten Mal etwa eine Minute ...",
        "Es fehlt das Programm uv. So kommt es auf den PC, danach noch einmal doppelklicken:",
        "Das Einrichten hat nicht geklappt, der Grund steht oben.",
        "Ist das Fenster noch offen? Dann dort zuerst das Programm beenden und noch einmal "
        "doppelklicken.",
    ]
    assert len(spoken[Language.ENGLISH]) == len(spoken[Language.GERMAN])
    rest = [line for line in lines if re.search(r"\becho\b", line) and "%SPRACHE%" not in line]
    assert set(rest) == {"@echo off", "echo.", "echo     winget install astral-sh.uv"}
    marks = {line[1:] for line in lines if line.startswith(":")}
    assert set(re.findall(r"(?:goto |call :)(\w+)", start)) == marks
    assert "($env:DATEN + '\\einstellungen.json')" in start


def test_the_symbol_has_every_size_windows_shows() -> None:
    symbol = (REPO / "scripts" / "teambuero.ico").read_bytes()
    kind, count = struct.unpack_from("<HH", symbol, 2)
    sizes = {symbol[6 + 16 * index] or 256 for index in range(count)}
    assert kind == 1
    assert {16, 24, 32, 48, 256} <= sizes
