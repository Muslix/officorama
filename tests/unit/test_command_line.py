import asyncio
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama import __main__ as command_line
from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.buero.adapters.own_files import PeopleFile, Settings
from officorama.buero.application.building import Building
from officorama.buero.domain.readings import Desk, Office
from officorama.buero.domain.state import Assignment, Readings, State, assemble
from officorama.buero.ports.sources import SourceError
from officorama.last.application.meter import Meter
from officorama.last.application.table import table
from officorama.last.domain.processes import Memory, Snapshot
from officorama.shared.language import Language
from officorama.shared.office import office_id
from officorama.sitzungen.adapters.transcript_files import folder_name
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.application.backstage import Backstage
from officorama.steuerung.domain.launch import StillRunningError, UnclearSessionsError
from officorama.steuerung.domain.models import PRESET
from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.recorder import Recorder
from officorama.verlauf.domain.days import Day
from officorama.verlauf.domain.recording import Look, Said
from tests.unit.computer import (
    MIB,
    FakeComputer,
    FakeLock,
    FakeRegistry,
    no_wait,
    process,
    snapshot,
)
from tests.unit.language import german
from tests.unit.terminals import FakeTerminals

pytestmark = pytest.mark.usefixtures("german_pc")
system_language = command_line.system_language

MEMORY = Memory(900 * MIB, 32000 * MIB, 100 * MIB, 12000 * MIB)


class BusyComputer(FakeComputer):
    def __init__(self) -> None:
        godot = process(8, 99, 9, name="Godot_v4.6-stable_win64.exe", session_hint="0a1b2c3d-4e")
        wsl = process(10, name="vmmemWSL", ram=300 * MIB)

        def at(taken: int) -> Snapshot:
            claude = process(7, 0, 3, name="claude.exe", cpu_time=taken // 2, ram=200 * MIB)
            return snapshot(taken, claude, godot, wsl, process(9, started=1), memory=MEMORY)

        super().__init__(at(0), at(1000))


def open_plainly(path: Path) -> BinaryIO:
    return path.open("rb")


class Processes:
    """Dieselben Prozesse wie in `BusyComputer`."""

    def started(self, pid: int) -> int | None:
        return {7: 3, 9: 1}.get(pid)


@pytest.fixture
def pc(german_pc: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ein Windows-PC mit Sitzungsliste und Godot-Sperre."""
    folder = tmp_path / ".claude" / "sessions"
    folder.mkdir(parents=True)
    entries = [
        {"pid": 7, "sessionId": "s-1", "name": "Grafik", "procStart": "3"},
        {"pid": 9, "sessionId": "s-2", "name": "Fremd", "procStart": "2"},
        {"pid": 55, "sessionId": "s-3", "name": "Weg"},
    ]
    for entry in entries:
        (folder / f"{entry['pid']}.json").write_text(json.dumps(entry), encoding="utf-8")
    (tmp_path / "Temp" / "wc_godot_sperre" / "beide").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(command_line, "WindowsLoadSource", BusyComputer)
    monkeypatch.setattr(command_line, "WindowsProcesses", Processes)
    monkeypatch.setattr(command_line, "WindowsTerminals", FakeTerminals)
    monkeypatch.setattr(command_line, "windows_language", lambda: "de_DE")
    monkeypatch.setattr(command_line, "open_shared", open_plainly)
    monkeypatch.setattr(Meter.__init__, "__defaults__", (no_wait,))


def test_claude_code_and_codex_may_keep_their_files_elsewhere(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(name, raising=False)
    usual = (tmp_path / ".claude", tmp_path / ".codex")
    assert (command_line.claude_folder(), command_line.codex_folder()) == usual
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "D:/Claude")
    monkeypatch.setenv("CODEX_HOME", "D:/Codex")
    moved = (Path("D:/Claude"), Path("D:/Codex"))
    assert (command_line.claude_folder(), command_line.codex_folder()) == moved


@pytest.mark.usefixtures("pc")
def test_measuring_prints_one_line_per_row_and_the_machine(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert command_line.main(["messen"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[1].split() == ["Grafik", "50.0", "200", "0.0", "0", "Claude"]
    assert lines[2].startswith("Unbekannte Sitzung 0a1b2c3d")
    assert lines[3].split() == ["WSL", "0.0", "300", "0.0", "0", "vmmemWSL"]
    assert lines[4].split()[:5] == ["Übriges", "50.0", "400", "0.0", "100"]
    assert lines[5].split()[:5] == ["Rechner", "100.0", "900", "0.0", "100"]
    assert lines[5].endswith("von 32000 MB RAM und 12000 MB VRAM")
    assert lines[6] == (
        "Godot-Plätze: 1 Unbekannte Sitzung 0a1b2c3d, 2 frei, jemand wartet auf beide Plätze"
    )
    assert "Fremd" not in "\n".join(lines)


@pytest.mark.usefixtures("pc")
def test_on_windows_the_office_measures_the_real_computer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    source = command_line.connected().usage
    assert source.interval == 2.0
    usage = source.read().value
    assert usage.machine
    assert usage.machine.ram_mb == 900
    assert [row.name for row in usage.rows][-2:] == ["WSL", "Übriges"]


@pytest.mark.usefixtures("pc")
def test_on_windows_the_office_shows_who_really_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    project = tmp_path / "Mein Spiel"
    project.mkdir()
    (project / "project.godot").touch()
    entry = {"pid": 7, "sessionId": "s-1", "name": "Grafik", "procStart": "3", "cwd": str(project)}
    (tmp_path / ".claude" / "sessions" / "7.json").write_text(json.dumps(entry), encoding="utf-8")
    transcript = tmp_path / ".claude" / "projects" / folder_name(str(project)) / "s-1.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text('{"type":"ai-title","aiTitle":"Das Tor"}\n', encoding="utf-8")
    own = tmp_path / "Officorama"
    own.mkdir()
    settings = {"bueros": [{"ordner": str(project)}]}
    (own / "einstellungen.json").write_text(json.dumps(settings), encoding="utf-8")

    start = command_line.open_steering().prepare({})
    (start.settings.parent / "sitzung").write_text("s-1", encoding="utf-8")

    async def look() -> State:
        building = Building(command_line.connected(), command_line.now)
        async with building.open():
            [office] = building.state().offices
            building.give_role(office.members[0].person.id, "Leitung")
            building.commands.hold(office.members[0].person.id)
            return building.state()

    # Ohne Angabe suchte asyncio hier nach der Schleife von Windows.
    state = asyncio.run(look(), loop_factory=asyncio.SelectorEventLoop)
    [office] = state.offices
    [member] = office.members
    assert (office.office.name, office.office.found, len(office.godot.seats)) == (
        "Mein Spiel", True, 2,
    )  # fmt: skip
    assert (member.person.name, member.person.desk) == ("Grafik", Desk.ART)
    assert member.assignment == Assignment(None, "Das Tor")
    assert member.load
    assert (member.load.cpu, member.load.ram_mb) == (50.0, 200)
    assert "Grafik" not in [row.name for row in state.other_loads]
    # Ohne Team gibt es keine Plätze zu merken.
    assert {path.name for path in own.iterdir()} == {
        "einstellungen.json", "personen.json", "post", "verbrauch.db",
    }  # fmt: skip
    assert [box.hold is None for box in command_line.mailboxes().all()] == [False]
    assert "Leitung" in (own / "personen.json").read_text(encoding="utf-8")


@pytest.mark.usefixtures("pc")
def test_the_team_files_belong_to_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    project = tmp_path / "Mein Spiel"
    tasks = project / "docs" / "team" / "AUFGABEN.md"
    tasks.parent.mkdir(parents=True)
    table = "| Nr. | Aufgabe | Wer |\n| --- | --- | --- |\n"
    task = "| 3 | Leuchtturm malen | Grafik |\n"
    tasks.write_text(f"## In Arbeit\n{table}{task}\n## Fertig\n{table}", encoding="utf-8")
    entry = {"pid": 7, "sessionId": "s-1", "name": "Grafik", "procStart": "3", "cwd": str(project)}
    (tmp_path / ".claude" / "sessions" / "7.json").write_text(json.dumps(entry), encoding="utf-8")
    sources = command_line.connected()
    office = Office(office_id(str(project)), "Mein Spiel", str(project))
    Settings(command_line.own_folder()).change_offices(lambda _: (office,))

    [person] = sources.people.read().value
    readings = Readings((office,), (person,), teams=sources.teams.read().value)
    [shown] = assemble(command_line.now(), readings, ()).offices
    assert shown.team
    assert task in sources.teams.read().value[office.id].leftover.sheet


@pytest.mark.usefixtures("pc")
def test_an_old_message_is_read_from_the_transcript_and_nothing_else_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    project = tmp_path / "Mein Spiel"
    project.mkdir()
    entry = {"pid": 7, "sessionId": "s-1", "name": "Grafik", "procStart": "3", "cwd": str(project)}
    (tmp_path / ".claude" / "sessions" / "7.json").write_text(json.dumps(entry), encoding="utf-8")
    office = Office(office_id(str(project)), "Mein Spiel", str(project))
    Settings(command_line.own_folder()).change_offices(lambda _: (office,))
    at, text = command_line.now(), "Das Tor klemmt.\n\n" + "Es geht nur halb auf. " * 60 + "Ende"
    given = {"to": "Spiel", "summary": "Tor", "message": text}
    call = {"type": "tool_use", "id": "a", "name": "SendMessage", "input": given}
    row = {
        "type": "assistant",
        "timestamp": at.isoformat(),
        "message": {"id": "m", "model": "claude-opus-5-6", "content": [call]},
    }
    transcript = tmp_path / ".claude" / "projects" / folder_name(str(project)) / "s-1.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text(json.dumps(row) + "\n", encoding="utf-8")

    sources = command_line.connected(command_line.witness())
    [person] = sources.people.read().value
    recorder = Recorder(HistoryFile(command_line.own_folder()))
    recorder.see(Look(at), [Said(at, str(project), person.id, "wer", text)])
    recorder.flush()
    days = sources.daybook
    assert days
    [said] = days.day((office,), at.date()).projects[0].said
    assert (said.cut, len(said.text) <= 140) == (True, True)
    assert days.message((office,), said.id) == said
    assert days.whole(said) == text
    assert b"Ende" not in (command_line.own_folder() / "verlauf.db").read_bytes()
    transcript.unlink()
    assert days.whole(said) is None


@pytest.mark.usefixtures("pc")
def test_the_board_lies_with_the_own_files_and_not_in_the_project(tmp_path: Path) -> None:
    sources = command_line.connected()
    assert sources.board is not None
    assert sources.boards.read().value == {}
    assert list(tmp_path.rglob("board.db")) == []
    sources.board.create("hafen", Draft(Texts("Leuchtturm malen")), USER)
    assert list(tmp_path.rglob("board.db")) == [command_line.own_folder() / "board.db"]
    assert sources.boards.read().value["hafen"].columns[Column.IDEAS] == 1


@pytest.mark.usefixtures("pc")
def test_an_office_speaks_what_its_project_does_or_else_what_the_page_does(tmp_path: Path) -> None:
    sources = command_line.connected()
    assert sources.attachments
    assert sources.language
    sources.language.remember(Language.ENGLISH)
    readme = "Das ist der Hafen. Er ist nicht fertig und wird von der Leitung gebaut."
    for name, text in (("deutsch", readme), ("leer", "")):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "README.md").write_text(text, encoding="utf-8")
        sources.attachments.open(str(folder))
    offices = Settings(command_line.own_folder()).offices()
    assert [each.language for each in offices] == [Language.GERMAN, Language.ENGLISH]


@pytest.mark.usefixtures("pc")
def test_on_windows_the_office_starts_a_session_with_its_mailbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    opened: list[Sequence[str]] = []

    class Terminals(FakeTerminals):
        def open_hidden(self, command: Sequence[str]) -> None:
            opened.append(command)

    monkeypatch.setattr(command_line, "WindowsTerminals", Terminals)
    sources = command_line.connected()
    starts, terminals = sources.starts, sources.terminals
    assert starts
    assert terminals
    assert starts.running() == {"s-1"}
    assert list(starts.earlier(str(tmp_path))) == []
    starts.start("spiel", str(tmp_path), PRESET, "Spiel (Mein Spiel)", role="Spiel")
    [mailbox] = command_line.mailboxes().all()
    [arguments] = opened
    order = json.loads(Path(arguments[-1]).read_text(encoding="utf-8"))
    assert Path(arguments[-1]).parent.name == mailbox.id
    assert order["hintergrund"]["abschied"].endswith("geht dieses Fenster zu.")
    assert (order["programm"], order["ordner"]) == ("claude.exe", str(tmp_path))
    given = dict(pairwise(order["argumente"]))
    settings = json.loads(Path(given["--settings"]).read_text(encoding="utf-8"))
    assert settings["permissions"] == {"allow": ["mcp__officorama__*"]}
    # Das Büro kennt sie schon, bevor sie da ist, und unter dieser Kennung ist sie am Board.
    access = Path(given["--mcp-config"])
    assert access.parent == command_line.own_folder() / "board"
    [me] = [
        each
        for each in PeopleFile(command_line.own_folder()).load()
        if each.sessions == (given["--session-id"],)
    ]
    assert (me.id, me.name, me.role) == (access.stem, "Spiel (Mein Spiel)", "Spiel")
    # Und ihren Einstieg bekommt sie von selbst.
    [entry] = settings["hooks"]["SessionStart"][-1]["hooks"]
    assert entry["args"][-3:] == [str(command_line.own_folder()), "spiel", me.id]
    assert sources.board
    sources.board.ask("spiel", QuestionDraft("Rot?", ("Ja", "Nein"), "Ja"), Actor(me.id, me.name))
    sources.board.answer("spiel", 1, "Nein", 1, USER)
    starts.start("spiel", str(tmp_path), PRESET, resume=given["--session-id"])
    [letters] = [box.letters for box in command_line.mailboxes().all() if box.id != mailbox.id]
    assert [each.text for each in letters] == [
        "Der Nutzer hat am Board selbst geantwortet.\nFrage 1: „Rot?“\nSeine Antwort: „Nein“"
    ]
    terminals.start_in_background(False)
    starts.start("spiel", str(tmp_path), PRESET)
    assert len(opened) == 2  # Das dritte ging mit einem gewöhnlichen Fenster auf.
    [server] = json.loads(access.read_text(encoding="utf-8"))["mcpServers"].values()
    assert server["args"][-3:] == [str(command_line.own_folder()), "spiel", me.id]


@pytest.mark.usefixtures("pc")
def test_every_window_comes_back_without_an_office(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(SystemExit):
        command_line.main(["fenster"])
    assert "Windows" in capsys.readouterr().err
    monkeypatch.setattr(sys, "platform", "win32")
    assert command_line.main(["fenster"]) == 0
    assert capsys.readouterr().out == "Kein Terminal ist versteckt.\n"
    monkeypatch.setattr(Backstage, "show_all", lambda _backstage: 2)  # pyright: ignore[reportUnknownArgumentType, reportUnknownLambdaType]
    assert command_line.main(["fenster"]) == 0
    assert capsys.readouterr().out == "2 Terminals sind wieder zu sehen.\n"


@pytest.mark.usefixtures("pc")
def test_starting_knows_everybody_the_office_has_seen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    sources = command_line.connected()
    sources.people.read()
    (tmp_path / ".claude" / "sessions" / "7.json").write_text("{", encoding="utf-8")
    assert sources.starts
    assert sources.starts.running() == {"s-1"}
    with pytest.raises(StillRunningError):
        sources.starts.start("spiel", str(tmp_path), PRESET, resume="s-1")
    # Ein Büro, das eben erst beginnt, weiß es nicht und lässt es deshalb.
    starts = command_line.connected().starts
    assert starts
    with pytest.raises(UnclearSessionsError):
        starts.start("spiel", str(tmp_path), PRESET, resume="s-1")


def test_elsewhere_the_own_folder_is_in_the_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert command_line.own_folder() == tmp_path / ".local" / "share" / "Officorama"


@pytest.mark.parametrize(
    ("there", "used"),
    [
        ((), "Officorama"),
        (("Officorama",), "Officorama"),
        (("Teambuero",), "Teambuero"),
        (("Officorama", "Teambuero"), "Teambuero"),
    ],
)
def test_the_folder_of_before_stays_in_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, there: tuple[str, ...], used: str
) -> None:
    """Nichts zieht um, und gefragt zu haben legt nichts an (ADR 0085)."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    for name in there:
        (tmp_path / name).mkdir()
    assert command_line.own_folder() == tmp_path / used
    assert {path.name for path in tmp_path.iterdir()} == set(there)


def test_a_file_with_the_name_of_before_is_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    (tmp_path / "Teambuero").touch()
    assert command_line.own_folder() == tmp_path / "Officorama"


def test_a_running_office_never_changes_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Auch nicht, wenn jemand daneben eine Fassung von vor der Umbenennung startet."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    before = command_line.own_folder()
    (tmp_path / "Teambuero").mkdir()
    assert command_line.own_folder() == before


ADDS_A_CARD = """
import sys
from officorama.__main__ import now, own_folder
from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft
print("bereit", flush=True)
sys.stdin.readline()
Board(BoardFile(own_folder()), now).create("hafen", Draft(Texts(sys.argv[1]), Column.NEXT), USER)
"""


@pytest.mark.parametrize("there", [None, "Teambuero"])
def test_two_starts_at_once_share_one_folder(tmp_path: Path, there: str | None) -> None:
    if there:
        (tmp_path / there).mkdir()
    starts = [
        subprocess.Popen(
            [sys.executable, "-c", ADDS_A_CARD, title],
            env=os.environ | {"LOCALAPPDATA": str(tmp_path)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        )
        for title in ("Kran", "Kai")
    ]
    for start in starts:
        assert start.stdout
        assert start.stdout.readline() == "bereit\n"
    for start in starts:
        assert start.stdin
        start.stdin.write("los\n")
        start.stdin.flush()
    for start in starts:
        start.communicate(timeout=30)
        assert start.returncode == 0
    [folder] = tmp_path.iterdir()
    assert folder.name == (there or "Officorama")
    text = Board(BoardFile(folder), command_line.now).as_markdown("hafen", "Hafen", german)
    assert "Kran" in text
    assert "Kai" in text


def test_elsewhere_the_office_says_why_there_is_no_load(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    sources = command_line.connected()
    for source in (sources.usage, sources.people):
        with pytest.raises(SourceError, match="nur unter Windows"):
            source.read()


def test_a_godot_without_a_session_still_takes_its_place() -> None:
    godot = process(8, name="Godot_v4.6-stable_win64.exe")
    meter = Meter(FakeComputer(snapshot(0, godot)), FakeRegistry(), FakeLock(), no_wait)
    assert table(meter.measure(), german).endswith("Godot-Plätze: 1 ohne Sitzung, 2 frei")


@pytest.fixture
def home(german_pc: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Ein leeres Zuhause, damit nie ins echte geschrieben wird."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return tmp_path


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[command_line.Server]:
    """Fängt den Server ab, statt ihn laufen zu lassen."""
    servers: list[command_line.Server] = []

    def run(server: command_line.Server) -> None:
        servers.append(server)
        server.started = True

    monkeypatch.setattr(command_line.Server, "run", run)
    return servers


@pytest.mark.usefixtures("home")
def test_going_on_works_without_a_running_office(capsys: pytest.CaptureFixture[str]) -> None:
    assert command_line.main(["weiter"]) == 0
    assert capsys.readouterr().out == "Niemand war auf Hold.\n"
    starts = [command_line.open_steering().prepare({}) for _ in range(3)]
    boxes = command_line.mailboxes()
    for start in starts[:2]:
        boxes.hold(start.mailbox)
    assert command_line.main(["weiter"]) == 0
    assert capsys.readouterr().out == "Hold gelöst: 2\n"
    assert [box.hold for box in boxes.all()] == [None] * 3
    assert starts[0].settings.parent.parent == command_line.own_folder() / "post"


@pytest.mark.usefixtures("home")
def test_going_on_says_who_is_still_on_hold(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    starts = [command_line.open_steering().prepare({}) for _ in range(2)]
    boxes = command_line.mailboxes()
    for start in starts:
        boxes.hold(start.mailbox)
    release = MailboxFolders.release

    def stuck(self: MailboxFolders, mailbox: str) -> None:
        if mailbox == starts[0].mailbox:
            raise PermissionError
        release(self, mailbox)

    monkeypatch.setattr(MailboxFolders, "release", stuck)
    assert command_line.main(["weiter"]) == 1
    said = capsys.readouterr()
    assert said.out == "Hold gelöst: 1\n"
    assert said.err == "Noch angehalten: 1. Versuch es gleich noch einmal.\n"


@pytest.mark.usefixtures("home")
def test_start_listens_only_on_this_computer(started: list[command_line.Server]) -> None:
    assert command_line.main(["start", "--port", "9000"]) == 0
    assert [(server.config.host, server.config.port) for server in started] == [("127.0.0.1", 9000)]


@pytest.mark.parametrize(
    ("arguments", "offices"),
    [([], 0), (["--vorfuehrung", "--zeit", "62"], 2), (["--vorfuehrung"], 2)],
)
@pytest.mark.usefixtures("home")
def test_start_shows_the_demo_only_on_request(arguments: list[str], offices: int) -> None:
    parsed = command_line.command_line(german).parse_args(["start", *arguments])
    building = command_line.chosen_building(parsed)

    async def look() -> int:
        async with building.open():
            state = building.state()
            assert state.at.tzinfo
            return len(state.offices)

    assert asyncio.run(look()) == offices


@pytest.mark.usefixtures("home")
def test_at_the_real_computer_a_day_goes_from_midnight_to_midnight() -> None:
    building = command_line.chosen_building(command_line.command_line(german).parse_args(["start"]))

    async def look() -> Day:
        async with building.open():
            assert building.reviewing
            return (await building.reviewing.day(date(2026, 12, 28)))[1]

    day = asyncio.run(look())
    assert (day.period.begin.date(), day.period.end.date()) == (
        date(2026, 12, 28),
        date(2026, 12, 29),
    )
    assert day.period.begin.hour == day.period.end.hour == 0
    assert day.recorded == ()


@pytest.mark.parametrize("arguments", [["--zeit", "5"], ["--vorfuehrung", "--zeit", "-1"]])
def test_a_time_needs_the_demo(arguments: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        command_line.main(["start", *arguments])
    assert "--zeit braucht --vorfuehrung" in capsys.readouterr().err


def test_a_language_needs_the_demo(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        command_line.main(["start", "--sprache", "en"])
    assert "--sprache braucht --vorfuehrung" in capsys.readouterr().err


def test_leaving_out_the_board_needs_the_demo(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        command_line.main(["start", "--ohne-board"])
    assert "--ohne-board braucht --vorfuehrung" in capsys.readouterr().err


@pytest.mark.parametrize(
    "option",
    ["--neuere-version", "--nach-absturz", "--neue-fassung", "--erster-start", "--nach-meetings"],
)
def test_what_went_wrong_is_only_made_up_in_the_demo(
    option: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        command_line.main(["start", option])
    assert f"{option} braucht --vorfuehrung" in capsys.readouterr().err


@pytest.mark.usefixtures("home")
@pytest.mark.parametrize(
    ("arguments", "language"),
    [([], "en"), (["--vorfuehrung"], "de"), (["--vorfuehrung", "--sprache", "en"], "en")],
)
def test_the_office_opens_in_a_language(
    arguments: list[str], language: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hier ist kein Windows, das eine nennt. Die Vorführung ist auf Deutsch erfunden."""
    monkeypatch.setattr(command_line, "system_language", system_language)
    monkeypatch.setattr(sys, "platform", "linux")
    parsed = command_line.command_line(german).parse_args(["start", *arguments])
    assert command_line.chosen_building(parsed).speech.language == language


@pytest.mark.usefixtures("home")
def test_a_server_that_cannot_start_reports_it(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(_server: command_line.Server) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(command_line.Server, "run", interrupted)
    assert command_line.main(["start"]) == 1
