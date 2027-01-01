"""Der erste Start: wann die Seite kommt, was sie weiß, und die Vorführung auf Wunsch."""

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import BinaryIO

import httpx2
import pytest

from officorama import __main__ as command_line
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_first_start import Lacks
from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.own_first_start import OwnFirstStart
from officorama.buero.application.building import Building
from officorama.buero.ports.first_start import Demonstration, Surroundings, System
from officorama.buero.ports.sources import SourceError
from officorama.programm.domain.stage import StageError
from officorama.steuerung.adapters.claude_setup import ClaudeSetup, find_claude
from officorama.steuerung.domain.readiness import Readiness, SignIn
from tests.unit.offices import NOON
from tests.unit.test_app import running
from tests.unit.test_diagnosis_web import allowed

ACCOUNT = {"oauthAccount": {"accountUuid": "erfunden"}}


def sign_in(home: Path, environment: dict[str, str] | None = None) -> SignIn:
    return (
        ClaudeSetup(home, lambda path: path.open("rb"), {"PATH": "", **(environment or {})})
        .look()
        .sign_in
    )


def write(path: Path, content: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


# Claude Code


def test_claude_code_is_found_where_the_terminal_finds_it(tmp_path: Path) -> None:
    program = tmp_path / ("claude.exe" if sys.platform == "win32" else "claude")
    program.touch(0o755)
    found = find_claude(tmp_path, {"PATH": str(tmp_path)})
    assert found
    assert Path(found) == program  # Windows nennt die Endung so, wie sie in PATHEXT steht.


def test_claude_code_is_found_right_after_installing_it(tmp_path: Path) -> None:
    """Dann steht der neue Pfad noch nicht in `PATH` des laufenden Büros."""
    setup = ClaudeSetup(tmp_path, lambda path: path.open("rb"), {"PATH": ""})
    assert not setup.look().installed
    program = tmp_path / ".local" / "bin" / "claude.exe"
    program.parent.mkdir(parents=True)
    program.touch()
    assert find_claude(tmp_path, {}) == str(program)
    assert setup.look().installed


@pytest.mark.parametrize(
    ("register", "settings", "environment"),
    [
        (ACCOUNT, {}, {}),
        ({"primaryApiKey": "erfunden"}, {}, {}),
        ({}, {"apiKeyHelper": "schluessel.cmd"}, {}),
        ({}, {"env": {"ANTHROPIC_AUTH_TOKEN": "erfunden"}}, {}),
        ({}, {}, {"CLAUDE_CODE_USE_BEDROCK": "1"}),
    ],
    ids=["Konto", "Schlüssel der Console", "Skript", "Einstellungen", "Umgebung"],
)
def test_who_can_work_is_signed_in(
    register: object, settings: object, environment: dict[str, str], tmp_path: Path
) -> None:
    write(tmp_path / ".claude.json", register)
    write(tmp_path / ".claude" / "settings.json", settings)
    assert sign_in(tmp_path, environment) is SignIn.THERE


def test_without_an_account_the_sign_in_is_missing(tmp_path: Path) -> None:
    assert sign_in(tmp_path) is SignIn.MISSING
    write(tmp_path / ".claude.json", {"oauthAccount": None, "numStartups": 1})
    write(tmp_path / ".claude" / "settings.json", {"env": "kaputt"})
    assert sign_in(tmp_path, {"ANTHROPIC_API_KEY": ""}) is SignIn.MISSING


def test_a_moved_folder_counts_instead(tmp_path: Path) -> None:
    moved = tmp_path / "Woanders"
    write(moved / ".claude.json", ACCOUNT)
    assert sign_in(tmp_path) is SignIn.MISSING
    assert sign_in(tmp_path, {"CLAUDE_CONFIG_DIR": str(moved)}) is SignIn.THERE


@pytest.mark.parametrize("content", ["{", "[1]", "\udcff"])
def test_what_nobody_can_read_is_unclear(content: str, tmp_path: Path) -> None:
    (tmp_path / ".claude.json").write_bytes(content.encode("utf-8", "surrogateescape"))
    assert sign_in(tmp_path) is SignIn.UNCLEAR


def test_looking_reads_only_the_two_files(tmp_path: Path) -> None:
    write(tmp_path / ".claude.json", ACCOUNT)
    write(tmp_path / ".claude" / "sessions" / "s-1.key", "geheim")
    before = {path: path.stat().st_mtime_ns for path in tmp_path.rglob("*")}
    read: list[str] = []

    def note(path: Path) -> BinaryIO:
        read.append(path.name)
        return path.open("rb")

    ClaudeSetup(tmp_path, note, {"PATH": ""}).look()
    assert read == [".claude.json", "settings.json"]
    assert {path: path.stat().st_mtime_ns for path in tmp_path.rglob("*")} == before


# Wann die Seite kommt


@pytest.mark.parametrize(
    ("content", "never"),
    [(None, True), ({"sprache": "de"}, True), ({"bueros": []}, False)],
    ids=["leerer Ordner", "nur die Sprache gewählt", "alle wieder geschlossen"],
)
def test_only_who_never_opened_an_office_begins(
    content: object, never: bool, tmp_path: Path
) -> None:
    path = tmp_path / "einstellungen.json"
    if content is not None:
        write(path, content)
    assert Settings(tmp_path).never_opened() is never


class Stage(Demonstration):
    def __init__(self) -> None:
        self.opened: list[str] = []
        self.closed = 0
        self.fails = False

    def open(self, language: str, /) -> str:
        if self.fails:
            raise StageError
        self.opened.append(language)
        return "http://127.0.0.1:1/"

    def close(self) -> None:
        self.closed += 1


def beginning(folder: Path, stage: Stage | None) -> Building:
    there = Surroundings(System.LINUX, reads="/heim/.claude", keeps="/heim/eigenes")
    first = OwnFirstStart(Settings(folder), there, lambda: Readiness(True, SignIn.UNCLEAR))
    return Building(replace(not_connected(), first_start=first, demonstration=stage), lambda: NOON)


def post(client: httpx2.Client, path: str) -> httpx2.Response:
    return client.post(path, headers=allowed(client))


def test_the_page_hears_what_is_there_and_gets_the_demonstration(tmp_path: Path) -> None:
    stage = Stage()
    with running(beginning(tmp_path, stage)) as (client, _, _):
        assert client.get("/api/erster-start").json() == {
            "offen": True,
            "claude": {"da": True, "anmeldung": "unklar"},
            "system": "linux",
            "liest": "/heim/.claude",
            "speichert": "/heim/eigenes",
            "vorfuehrung": True,
        }
        assert client.post("/api/vorfuehrung").status_code == 403
        assert stage.opened == []
        assert post(client, "/api/vorfuehrung").json() == {"adresse": "http://127.0.0.1:1/"}
        stage.fails = True
        refused = post(client, "/api/vorfuehrung")
        assert refused.status_code == 503
        assert "Vorführung" in refused.json()["detail"]
        assert stage.closed == 0
    assert stage.opened == ["de"]
    assert stage.closed == 1


def test_without_a_demonstration_there_is_none_to_open(tmp_path: Path) -> None:
    with running(beginning(tmp_path, None)) as (client, _, _):
        assert client.get("/api/erster-start").json()["vorfuehrung"] is False
        assert post(client, "/api/vorfuehrung").status_code == 404


def test_unreadable_settings_are_no_first_start(tmp_path: Path) -> None:
    path = tmp_path / "einstellungen.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(SourceError):
        Settings(tmp_path).never_opened()
    with running(beginning(tmp_path, None)) as (client, _, _):
        assert client.get("/api/erster-start").json()["offen"] is False


# Die Vorführung


@pytest.mark.parametrize(
    ("lacks", "found", "suggested"),
    [
        (Lacks.NOTHING, {"da": True, "anmeldung": "da"}, True),
        (Lacks.CLAUDE, {"da": False, "anmeldung": "fehlt"}, True),
        (Lacks.SIGN_IN, {"da": True, "anmeldung": "fehlt"}, True),
        (Lacks.FOLDERS, {"da": True, "anmeldung": "da"}, False),
    ],
)
def test_the_demo_plays_the_first_start_until_an_office_opens(
    lacks: Lacks, found: object, suggested: bool
) -> None:
    sources, clock = demo(lacks=lacks)
    assert sources.attachments
    assert bool(sources.attachments.recent()) is suggested
    with running(Building(sources, clock)) as (client, _, _):
        begin = client.get("/api/erster-start").json()
        assert begin["offen"]
        assert begin["claude"] == found
        sources.attachments.open(r"D:\Projekte\Mondhafen")
        assert not client.get("/api/erster-start").json()["offen"]


def test_the_usual_demo_has_begun_long_ago() -> None:
    sources, _ = demo()
    assert sources.first_start
    assert not sources.first_start.never_opened()


@pytest.mark.parametrize(
    ("platform", "system"), [("win32", System.WINDOWS), ("linux", System.LINUX)]
)
def test_the_real_office_names_its_own_places(
    platform: str, system: System, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(sys, "platform", platform)
    first = command_line.first_start(Settings(tmp_path))
    assert first.surroundings == Surroundings(
        system, str(command_line.claude_folder()), str(command_line.own_folder())
    )


def test_the_demonstration_runs_beside_the_office_and_knows_the_way_back() -> None:
    stage = command_line.open_demonstration(4711)
    try:
        address = stage.open("en")
        page = httpx2.get(address).text
        assert '<html lang="en"' in page
        assert 'content="http://127.0.0.1:4711/"' in page
        state = httpx2.get(f"{address}api/stand").json()
        assert [office["name"] for office in state["bueros"]] == ["Moon Harbour", "Club Website"]
    finally:
        stage.close()
    with pytest.raises(httpx2.ConnectError):
        httpx2.get(address)


def test_an_office_of_its_own_has_no_way_back() -> None:
    with running(Building(not_connected(), lambda: NOON)) as (client, _, _):
        assert 'name="zurueck" content=""' in client.get("/").text
