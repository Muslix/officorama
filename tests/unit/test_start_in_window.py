"""`start --fenster` von Anfang bis Ende, so wie es „Officorama starten.bat“ aufruft."""

import http.client
import logging
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from officorama import __main__ as command_line
from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from officorama.diagnose.domain.trouble import Crash
from officorama.programm.adapters.local_port import claim
from officorama.programm.application import window
from tests.unit.desktop import FakeDesktop
from tests.unit.language import german

pytestmark = pytest.mark.usefixtures("german_pc")


@pytest.fixture
def own_folder(german_pc: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Eigenes Zuhause und danach wieder das alte Protokoll."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield tmp_path / "Officorama"
    for handler in set(root.handlers) - set(handlers):
        root.removeHandler(handler)
        handler.close()
    root.setLevel(level)


@pytest.fixture
def port() -> int:
    free = claim("127.0.0.1", 0)
    assert free
    with free:
        return int(free.getsockname()[1])


def double_click(monkeypatch: pytest.MonkeyPatch, desktop: FakeDesktop, port: int) -> int:
    monkeypatch.setattr(command_line, "WindowsDesktop", lambda: desktop)
    demo = ["start", "--fenster", "--vorfuehrung", "--zeit", "62", "--port", str(port)]
    return command_line.start_in_window(command_line.command_line(german).parse_args(demo), german)


def close(port: int) -> None:
    """Wie der Knopf „Büro schließen“."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", "/")
    page = connection.getresponse().read().decode()
    token = page.split('name="kennzeichen" content="')[1].split('"')[0]
    headers = {"Origin": f"http://127.0.0.1:{port}", "X-Officorama-Kennzeichen": token}
    connection.request("POST", "/api/beenden", headers=headers)
    assert connection.getresponse().status == 204


def test_a_double_click_opens_and_the_button_closes(
    own_folder: Path, port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = FakeDesktop(), FakeDesktop(open_window=True)
    codes: list[int] = []
    office = threading.Thread(target=lambda: codes.append(double_click(monkeypatch, first, port)))
    office.start()
    for _ in range(1000):
        if first.done:
            break
        time.sleep(0.01)
    [(what, _, address)] = first.done
    assert (what, address) == ("run", f"--app=http://127.0.0.1:{port}/")

    assert double_click(monkeypatch, second, port) == 0
    assert (second.done, office.is_alive(), codes) == ([("front",)], True, [])

    close(port)
    office.join(10)
    assert (codes, first.complaints, second.complaints) == ([0], [], [])

    log = (own_folder / "programm.log").read_text(encoding="utf-8")
    for line in ("Fenster geöffnet mit msedge.exe", "nur das Fenster kommt", "Büro geschlossen"):
        assert line in log
    assert "GET /" not in log


def test_after_an_update_the_open_window_stays(
    own_folder: Path, port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Die Seite lädt sich selbst neu. Ein zweites Fenster gibt es nur, wenn keines mehr da ist."""
    for is_open in (True, False):
        desktop = FakeDesktop(open_window=is_open)
        monkeypatch.setattr(command_line, "chosen_building", Yesterday())
        monkeypatch.setattr(command_line, "WindowsDesktop", lambda desktop=desktop: desktop)
        arguments = ["start", "--fenster", "--nach-update", "--port", str(port)]
        parsed = command_line.command_line(german).parse_args(arguments)
        office = threading.Thread(target=command_line.start_in_window, args=(parsed, german))
        office.start()
        while office.is_alive() and not desktop.done:
            time.sleep(0.01)
        close(port)
        office.join(10)
        assert [done[0] for done in desktop.done] == (["front"] if is_open else ["front", "run"])


def test_an_occupied_port_is_said_and_nothing_is_read(
    own_folder: Path, port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def must_not_happen(*_: object) -> None:
        raise AssertionError

    monkeypatch.setattr(command_line, "chosen_building", must_not_happen)
    monkeypatch.setattr(window, "PAUSE", 0)
    stranger = claim("127.0.0.1", port)
    assert stranger
    desktop = FakeDesktop()
    with stranger:
        assert double_click(monkeypatch, desktop, port) == 1
    [text] = desktop.complaints
    assert f"Port {port} ist belegt" in text
    assert "docs/anleitung.md" in text
    assert [path.name for path in own_folder.iterdir()] == ["programm.log"]


@pytest.mark.parametrize("failure", [RuntimeError("Platte voll"), SystemExit(3)])
def test_a_crash_leaves_a_message_and_a_trace(
    own_folder: Path, port: int, monkeypatch: pytest.MonkeyPatch, failure: BaseException
) -> None:
    def crash(*_: object) -> None:
        raise failure

    monkeypatch.setattr(command_line, "chosen_building", crash)
    desktop = FakeDesktop()
    assert double_click(monkeypatch, desktop, port) == 1
    [text] = desktop.complaints
    assert str(own_folder / "programm.log") in text
    assert "Traceback" in (own_folder / "programm.log").read_text(encoding="utf-8")


class Yesterday:
    """Ersetzt `chosen_building`: Was erfuhr es vom vorigen Mal, und wie geht es diesmal aus?"""

    def __init__(self, failure: Exception | None = None) -> None:
        self.failure = failure
        self.crash: Crash | None = None

    def __call__(self, _: object, crash: Crash | None) -> Building:
        self.crash = crash
        if self.failure:
            raise self.failure
        return Building(*demo(standing_at=62), pace=Pace(publish=0.01))


def open_really(
    monkeypatch: pytest.MonkeyPatch, port: int, failure: Exception | None = None
) -> tuple[int, Crash | None]:
    """Ohne Vorführung: So schreibt es auf, dass es läuft. Öffnet und schließt."""
    chosen = Yesterday(failure)
    monkeypatch.setattr(command_line, "chosen_building", chosen)
    monkeypatch.setattr(command_line, "WindowsDesktop", lambda: desktop)
    desktop = FakeDesktop()
    arguments = command_line.command_line(german).parse_args(
        ["start", "--fenster", "--port", str(port)]
    )
    codes: list[int] = []
    office = threading.Thread(
        target=lambda: codes.append(command_line.start_in_window(arguments, german))
    )
    office.start()
    while office.is_alive() and not desktop.done:
        time.sleep(0.01)
    if desktop.done:
        close(port)
    office.join(10)
    return codes[0], chosen.crash


def test_a_crash_is_told_at_the_next_start_and_only_then(
    own_folder: Path, port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = own_folder / "lauf.json"
    assert open_really(monkeypatch, port) == (0, None)
    assert not run.exists()

    assert open_really(monkeypatch, port, ValueError("Der Nutzer will ein Tor")) == (1, None)
    assert "Tor" not in run.read_text(encoding="utf-8")

    code, crash = open_really(monkeypatch, port)
    assert crash
    assert crash.fault.kind == "ValueError"
    assert crash.at
    assert (code, run.exists()) == (0, False)
    assert open_really(monkeypatch, port) == (0, None)


def seven(*_: object) -> int:
    return 7


def test_the_own_window_is_only_for_windows(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(SystemExit):
        command_line.main(["start", "--fenster"])
    assert "nur unter Windows" in capsys.readouterr().err
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(command_line, "start_in_window", seven)
    assert command_line.main(["start", "--fenster"]) == 7
