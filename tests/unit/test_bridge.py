"""Von einer Fassung mit dem alten Paket zu dieser und zurück (ADR 0088). Es zählt, wer am Ende
läuft und wen eine Sitzung erreicht, die schon vorher lief."""

import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
from collections.abc import Generator, Sequence
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

import officorama.__main__ as program
import teambuero.__main__ as bridge
from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft
from officorama.fassung.adapters import installations, switch
from officorama.fassung.adapters.installations import Here, Installations
from officorama.shared import pointer
from tests.unit.offices import NOON
from tests.unit.test_installations import FakeShelf
from tests.unit.test_releases import a_release, posix
from tests.unit.test_switching import GONE

SOURCES = Path(__file__).parents[2] / "src"
OLD, NEW = "teambuero", "officorama"
BEFORE, AFTER = "v0.21.0", "v0.22.0"

POINTER = '''
def folder_in_force(own: str) -> str | None:
    """`None`, wenn niemand etwas gesagt hat oder es sie nicht mehr gibt."""
    try:
        lines = Path(own, NAME).read_text(encoding="utf-8").splitlines()
    except OSError, UnicodeDecodeError:
        return None
    there = len(lines) > 1 and os.path.isfile(os.path.join(lines[1], "src", "teambuero", "main.py"))
    return lines[1] if there else None


def follow(own: str, module: str) -> None:
    folder = folder_in_force(own)
    if folder is None or os.path.samefile(os.path.join(folder, "src"), SOURCES):
        return
    for name in [each for each in sys.modules if each.partition(".")[0] == "teambuero"]:
        del sys.modules[name]
    sys.path.insert(0, os.path.join(folder, "src"))
    runpy.run_module(module, run_name="__main__")
'''
"""Wort für Wort aus v0.21.0, wie auch die beiden Zeilen unten. Sie liegen beim Nutzer und ändern
sich nicht mehr."""
HOOK = """
        path = os.path.join(folder, "src", "teambuero", "steuerung", "adapters", "hook.py")
"""
FOLLOWS = 'follow(sys.argv[1], "teambuero.board.adapters.{}")'

ACCESS = """
import json, sys
from pathlib import Path
from {0}.board.adapters.access_files import AccessFiles
from {0}.steuerung.adapters.hook_file import hooks
own = Path(sys.argv[1])
access = AccessFiles(own, sys.executable)
[(name, server)] = json.loads(access.write("hafen", "k-1").read_text("utf-8"))["mcpServers"].items()
settings = hooks(own / "post" / "k-1", access.entry("hafen", "k-1"))
print(json.dumps([name, server, settings]))
"""


def in_the_file(path: Path, *changes: tuple[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in changes:
        assert text.count(old) == 1, (path, old)
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")


def copied(folder: Path, name: str) -> Path:
    """Diese Fassung in ihrem eigenen Ordner."""
    ignored = shutil.ignore_patterns("__pycache__", "*.woff2", "*.png", "*.webp")
    shutil.copytree(SOURCES, folder / "src", ignore=ignored)
    (folder / "VERSION").write_text(name, encoding="utf-8")
    starter = folder / ".venv" / "bin" / "python"
    starter.parent.mkdir(parents=True)
    text = f'#!/bin/sh\nPYTHONPATH="{folder}/src" exec "{sys.executable}" "$@"\n'
    starter.write_text(text, encoding="utf-8", newline="\n")
    starter.chmod(0o755)
    return folder


def as_before(folder: Path) -> Path:
    """Wie v0.21.0: nur das alte Paket, und es kennt nur sich."""
    shutil.rmtree(folder / "src" / OLD)
    package = (folder / "src" / NEW).rename(folder / "src" / OLD)
    for path in package.rglob("*.py"):
        text = path.read_text(encoding="utf-8").replace(NEW, OLD)
        path.write_text(text, encoding="utf-8", newline="\n")
    path = package / "shared" / "pointer.py"
    head, _, _ = path.read_text(encoding="utf-8").partition("PACKAGES = ")
    path.write_text(head + POINTER, encoding="utf-8", newline="\n")
    path = package / "steuerung" / "adapters" / "hook.py"
    text = path.read_text(encoding="utf-8")
    begin = text.index("        # Eine Fassung von vor der Umbenennung")
    end = text.index("        if os.path.samefile(path, script)")
    path.write_text(text[:begin] + HOOK[1:] + text[end:], encoding="utf-8", newline="\n")
    adapters = package / "board" / "adapters"
    for name in ("entry_call", "mcp_call"):
        new = f'follow(sys.argv[1], "board.adapters.{name}")'
        in_the_file(adapters / f"{name}.py", (new, FOLLOWS.format(name)))
    in_the_file(
        package / "fassung" / "adapters" / "installations.py",
        ("CHECKOUT, FOLDER, PACKAGES, package_in", "CHECKOUT, FOLDER"),
        ("package_in(folder) or PACKAGES[0]", f'"{OLD}"'),
    )
    # Nur damit der Test merkt, welche geantwortet hat.
    in_the_file(path, ('INTRODUCTION = "vorstellung"', 'INTRODUCTION = "vorstellung-alt"'))
    said = '"hookEventName": "SessionStart", '
    in_the_file(adapters / "entry_call.py", (said, f'{said}"von": "alt", '))
    return folder


class Pc:
    def __init__(self, root: Path) -> None:
        self.own = root / "Lokal" / "Teambuero"
        self.box = self.own / "post" / "k-1"
        self.box.mkdir(parents=True)
        for name, text in (("vorstellung", NEW), ("vorstellung-alt", OLD)):
            (self.box / name).write_text(text, encoding="utf-8")
        person = {"id": "k-1", "name": "Weiter am Kran", "chosen_role": "Spiel"}
        (self.own / "personen.json").write_text(json.dumps([person]), encoding="utf-8")
        board = Board(BoardFile(self.own), lambda: NOON)
        board.create("hafen", Draft(Texts("Kran"), Column.NEXT), USER)
        self.old = as_before(copied(root / "daheim", BEFORE))
        self.new = copied(self.own / "fassungen" / AFTER, AFTER)
        with closing(socket.socket()) as probe:
            probe.bind(("127.0.0.1", 0))
            self.port: int = probe.getsockname()[1]
        self.jobs: list[Any] = []
        self.office_process: Any = None

    def points(self, folder: Path) -> None:
        text = f"{folder.name}\r\n{folder}\r\n"
        (self.own / pointer.NAME).write_text(text, encoding="utf-8", newline="")

    def office(self, version: str, folder: Path) -> Installations:
        here = Here(lambda: version, folder, self.port, {"board.db": 1})
        return Installations(
            self.own, here, FakeShelf(), "", lambda _: 0, lambda: NOON, windows=False
        )

    def update(self) -> Any:
        """Der Auftrag, wie ihn die alte Fassung schreibt: Sie kennt nur den alten Aufruf."""
        office = self.office(BEFORE, self.old)
        office.switch(a_release(AFTER), office.save())
        job = self.jobs.pop()
        for side in ("von", "nach"):
            job[side]["befehl"][1:4] = ["-m", OLD, "start"]
        return job

    def way_back(self) -> Any:
        self.office(AFTER, self.new).back()
        return self.jobs.pop()

    def asks(self, path: str) -> Any:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request("GET", path)
            return json.loads(connection.getresponse().read())
        except OSError:
            return None
        finally:
            connection.close()

    def ends(self) -> None:
        """Das Büro beendet sich, bevor es umschaltet."""
        self.office_process.kill()
        self.office_process.wait(10)

    @property
    def runs(self) -> str | None:
        """Welche Fassung gerade läuft."""
        seen = self.asks("/api/fassung")
        return seen and seen["laeuft"]

    @property
    def report(self) -> Any:
        state = (self.own / "fassungen" / "stand.json").read_text(encoding="utf-8")
        return json.loads(state)["meldung"]

    @property
    def in_force(self) -> str:
        return (self.own / pointer.NAME).read_text(encoding="utf-8").splitlines()[1]


class Running:
    """Eine Sitzung mit den Befehlen, die ihr die Fassung beim Start gab, aus der sie kommt."""

    def __init__(self, pc: Pc, folder: Path) -> None:
        self.package = NEW if (folder / "src" / NEW).is_dir() else OLD
        call = [sys.executable, "-c", ACCESS.format(self.package), str(pc.own)]
        made = subprocess.run(
            call,
            env=os.environ | {"PYTHONPATH": str(folder / "src")},
            capture_output=True,
            check=True,
            timeout=30,
        )
        self.server, server, settings = json.loads(made.stdout)
        self.allowed = settings["permissions"]["allow"]
        self._starts = settings["hooks"]["SessionStart"]
        self._command = [server["command"], *server["args"]]
        self._board = self._connect()

    def _connect(self) -> subprocess.Popen[bytes]:
        return subprocess.Popen(self._command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def reaches(self) -> set[str]:
        """Aus welchem Paket ihr Board, ihr Einstieg und ihr Hook antworten."""
        with self._connect() as again:
            found = {_introduced(self._board), _introduced(again)}
        entry = json.loads(self._hook(-1))["hookSpecificOutput"]
        assert "Du bist Spiel." in entry["additionalContext"]
        hook = json.loads(self._hook(1))["hookSpecificOutput"]["additionalContext"]
        return found | {OLD if entry.get("von") else NEW, hook}

    def _hook(self, which: int) -> bytes:
        [handler] = self._starts[which]["hooks"]
        given = json.dumps({"hook_event_name": "SessionStart", "session_id": "s-1"}).encode()
        command = [handler["command"], *handler["args"]]
        done = subprocess.run(command, input=given, capture_output=True, timeout=30)
        assert (done.returncode, done.stderr) == (0, b"")
        return done.stdout


def _introduced(board: subprocess.Popen[bytes]) -> str:
    assert board.stdin
    assert board.stdout
    board.stdin.write(b'{"jsonrpc": "2.0", "id": 1, "method": "initialize"}\n')
    board.stdin.flush()
    return json.loads(board.stdout.readline())["result"]["serverInfo"]["name"]


@pytest.fixture
def pc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Pc]:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Lokal"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(installations, "PATIENCE", 20)
    pc = Pc(tmp_path)
    popen = subprocess.Popen
    started: list[Any] = []

    def start(command: Sequence[str], **options: Any) -> Any:
        if switch.__file__ in command:
            pc.jobs.append(json.loads(Path(command[-1]).read_text(encoding="utf-8")))
            return None
        started.append(popen(command, **options))
        if "start" in command:
            pc.office_process = started[-1]
        return started[-1]

    monkeypatch.setattr(subprocess, "Popen", start)
    yield pc
    for process in started:
        if process.poll() is None:
            process.kill()
            process.wait(10)


@posix
def test_the_update_and_the_way_back_with_a_session_that_goes_on(pc: Pc) -> None:
    before = Running(pc, pc.old)
    assert (before.server, before.allowed) == (OLD, ["mcp__teambuero__*"])
    assert before.reaches() == {OLD}

    assert switch.switch(pc.update(), GONE) == 0
    assert (pc.runs, pc.in_force) == (AFTER, str(pc.new))
    assert pc.report["grund"] is None
    # Doppelklickt der Nutzer die alte Startdatei, erkennt auch die alte Fassung das Büro.
    assert pc.asks("/health") == {"status": "ok", "programm": OLD}
    assert before.reaches() == {NEW}
    since = Running(pc, pc.new)
    assert (since.server, since.allowed) == (NEW, ["mcp__officorama__*"])
    assert since.reaches() == {NEW}

    job = pc.way_back()
    pc.ends()
    assert switch.switch(job, GONE) == 0
    assert (pc.runs, pc.in_force) == (BEFORE, str(pc.old))
    assert (pc.report["zurueck"], pc.report["grund"]) == (True, None)
    assert before.reaches() == since.reaches() == {OLD}


@posix
def test_if_the_new_one_does_not_come_the_old_package_runs_again(pc: Pc) -> None:
    before = Running(pc, pc.old)
    (pc.new / "src" / NEW / "__main__.py").unlink()
    assert switch.switch(pc.update(), GONE) == 1
    assert (pc.runs, pc.in_force) == (BEFORE, str(pc.old))
    assert pc.report["grund"] == "start"
    assert before.reaches() == {OLD}


@pytest.mark.parametrize("back", [False, True])
def test_if_the_power_fails_after_the_pointer_sessions_reach_the_one_in_force(
    pc: Pc, back: bool
) -> None:
    """Kein Büro läuft, und niemand hat den Wechsel zu Ende gebracht."""
    sessions = [Running(pc, pc.old), Running(pc, pc.new)]
    pc.points(pc.new)
    if back:
        pc.points(pc.old)
    for session in sessions:
        assert session.reaches() == {OLD if back else NEW}


def test_a_session_goes_on_when_git_pull_swaps_the_code_under_it(pc: Pc) -> None:
    """Der Ordner ist derselbe, nur das alte Paket darin ist auf einmal die Brücke."""
    before = Running(pc, pc.old)
    assert before.reaches() == {OLD}
    shutil.rmtree(pc.old / "src")
    shutil.copytree(pc.new / "src", pc.old / "src")
    assert before.reaches() == {NEW}


def test_the_old_command_does_the_same(pc: Pc) -> None:
    def said(package: str) -> bytes:
        call = [sys.executable, "-m", package, "--help"]
        return subprocess.run(call, cwd=pc.new / "src", capture_output=True, check=True).stdout

    assert said(OLD) == said(NEW)
    assert said(NEW)
    # Der Befehl `teambuero` ruft diese Funktion auf.
    assert bridge.main is program.main


def test_without_the_new_hook_the_old_path_stops_nobody(pc: Pc) -> None:
    (pc.new / "src" / NEW / "steuerung" / "adapters" / "hook.py").unlink()
    hook = pc.new / "src" / OLD / "steuerung" / "adapters" / "hook.py"
    call = [sys.executable, "-I", "-S", str(hook), "melden", str(pc.box)]
    done = subprocess.run(call, input=b"{}", capture_output=True, timeout=30)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
