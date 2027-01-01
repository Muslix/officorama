"""Der Befehl für eine neue oder fortgesetzte Sitzung und das Skript, das ihn ausführt."""

import ctypes
import errno
import io
import json
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath

import pytest

from officorama.shared.language import Language, Sentence, speaking
from officorama.steuerung.adapters import start
from officorama.steuerung.adapters.order_files import OrderFiles
from officorama.steuerung.domain.background import Launched
from officorama.steuerung.domain.launch import (
    board_command,
    claude_arguments,
    session_name,
    terminal_arguments,
    usual_places,
)
from officorama.steuerung.domain.models import (
    EFFORTS,
    LONGEST_MODEL,
    MODELS,
    PRESET,
    ModelChoice,
    UnknownEffortError,
    UnknownModelError,
)
from officorama.steuerung.ports.terminals import Background

BEGUN = datetime(2026, 12, 28, 10, tzinfo=UTC)
UNSEEN = Background("0a-1", BEGUN, "Spiel (Mein Spiel)", "Mit der Eingabetaste geht es zu.")
SETTINGS = Path("post") / "k-1" / "settings.json"


@pytest.mark.parametrize(
    ("project", "name"),
    [
        ("Mein Spiel", "Leitung (Mein Spiel)"),
        ("Größe & Maß", "Leitung (Größe Maß)"),
        ('a"b%PATH%|c;d (alt)', "Leitung (a b PATH c d alt)"),
        ("C#-Übung, v1.2+", "Leitung (C#-Übung, v1.2+)"),
        ("***", "Leitung"),
    ],
)
def test_the_name_says_role_and_project_and_nothing_a_shell_could_read(
    project: str, name: str
) -> None:
    assert session_name("Leitung", project) == name


def test_a_new_session_gets_a_name_a_model_the_hooks_and_auto_mode() -> None:
    model = ModelChoice("sonnet", "medium")
    assert claude_arguments(SETTINGS, "Kennwort: x", model, "Spiel (Mein Spiel)") == [
        *("--name", "Spiel (Mein Spiel)", "--model", "sonnet", "--effort", "medium"),
        *("--permission-mode", "auto"),
        *("--settings", str(SETTINGS), "--append-system-prompt", "Kennwort: x"),
    ]


def test_a_first_task_is_the_last_word_of_the_command() -> None:
    task = "Du bist Spiel. Lies deine Übergabe."
    with_task = claude_arguments(SETTINGS, "Kennwort: x", PRESET, "Spiel", task=task)
    assert with_task == [*claude_arguments(SETTINGS, "Kennwort: x", PRESET, "Spiel"), task]


def test_an_earlier_session_goes_on_by_its_id_and_never_silently_with_its_old_model() -> None:
    assert claude_arguments(SETTINGS, "Kennwort: x", PRESET, resume="0a-1") == [
        *("--resume", "0a-1", "--model", "opus", "--effort", "xhigh"),
        *("--permission-mode", "auto"),
        *("--settings", str(SETTINGS), "--append-system-prompt", "Kennwort: x"),
    ]


def test_a_session_gets_the_board_and_a_new_one_its_own_id() -> None:
    board = Path("eigenes") / "board" / "p1.json"
    new = claude_arguments(SETTINGS, "x", PRESET, "Spiel", session="0a-1", board=board)
    assert new[:2] == ["--session-id", "0a-1"]
    # Die Liste hinter `--mcp-config` endet erst bei der nächsten Angabe.
    assert new[-4:] == ["--mcp-config", str(board), "--append-system-prompt", "x"]
    assert "--mcp-config" in claude_arguments(SETTINGS, "x", PRESET, resume="0a-1", board=board)


def test_the_command_for_the_terminal_survives_a_folder_with_spaces() -> None:
    board = PureWindowsPath("C:\\Eigene Dateien\\p1.json")
    assert board_command("0a-1", board) == (
        'claude --resume 0a-1 --mcp-config "C:\\Eigene Dateien\\p1.json"'
    )


@pytest.mark.parametrize(
    "model", [*MODELS, "claude-opus-4-1", "claude-haiku-4-5-20251001", "claude-sonnet-5-6[1m]"]
)
def test_an_exact_model_reaches_claude_code_as_it_is_even_if_it_is_gone(model: str) -> None:
    """Ob es das Modell noch gibt, weiß nur Claude Code und sagt es im Terminal. Still ein anderes
    zu nehmen, sähe aus wie die Wahl des Nutzers."""
    command = claude_arguments(SETTINGS, "x", ModelChoice(model, "low"))
    assert command[command.index("--model") + 1] == model


@pytest.mark.parametrize(
    "model",
    [
        *("", "gpt", "Opus", "claude", "claude-", "claude-opus 5", 'claude-x" & del', "claude-x;y"),
        *("--resume", "claude-opus-5-6\n", "claude-ä", "claude-x[2m]"),
        "claude-" + "x" * LONGEST_MODEL,
    ],
)
def test_nothing_else_the_user_writes_gets_into_a_command(model: str) -> None:
    with pytest.raises(UnknownModelError):
        ModelChoice(model, "low")


def test_only_the_five_levels_exist() -> None:
    assert [ModelChoice("opus", effort).effort for effort in EFFORTS] == list(EFFORTS)
    for effort in ("", "ultra", "HIGH", "high --resume"):
        with pytest.raises(UnknownEffortError):
            ModelChoice("opus", effort)


def test_nothing_is_allowed_beyond_auto_mode() -> None:
    for resume in (None, "0a-1"):
        command = claude_arguments(SETTINGS, "x", PRESET, "Spiel", resume)
        assert not [each for each in command if "dangerously" in each or "bypass" in each]


def test_the_terminal_opens_its_own_window_in_the_folder_of_the_office() -> None:
    folder = "E:\\Übung & Spaß\\Mein; Spiel"
    command = ["python.exe", "-I", "-S", "start.py", "C:\\Büro; alt\\start.json"]
    assert terminal_arguments(folder, "Leitung (Mein Spiel)", command) == [
        *("--window", "new", "new-tab", "--title", "Leitung (Mein Spiel)"),
        *("--suppressApplicationTitle", "--startingDirectory", "E:\\Übung & Spaß\\Mein\\; Spiel"),
        *("python.exe", "-I", "-S", "start.py", "C:\\Büro\\; alt\\start.json"),
    ]


def test_without_a_name_claude_code_names_the_tab_itself() -> None:
    assert terminal_arguments("E:\\Mein Spiel", None, ["python.exe"]) == [
        *("--window", "new", "new-tab", "--startingDirectory", "E:\\Mein Spiel", "python.exe")
    ]


def test_the_new_session_does_not_think_it_belongs_to_another() -> None:
    environment = {
        "PATH": "x",
        "CLAUDECODE": "1",
        "CLAUDE_CODE_CHILD_SESSION": "1",
        "claude_code_entrypoint": "cli",
        "CLAUDE_CONFIG_DIR": "y",
    }
    assert start.cleaned(environment) == {"PATH": "x", "CLAUDE_CONFIG_DIR": "y"}


def test_an_exe_gets_its_arguments_as_a_list() -> None:
    assert start.command_line("C:\\a b\\claude.exe", ["--name", 'x "&%']) == [
        *("C:\\a b\\claude.exe", "--name", 'x "&%')
    ]


@pytest.mark.parametrize(
    ("argument", "written"),
    [
        ("Größe", "Größe"),
        ("a & b | c ^ d", "a & b | c ^ d"),
        ("100 %PATH%", "100 %%cd:~,%PATH%%cd:~,%"),
        ('sagt "ja"', 'sagt ""ja""'),
        ('C:\\a\\"b', 'C:\\a\\\\""b'),
        ("C:\\a b\\", "C:\\a b\\\\"),
        ("C:\\a\\b", "C:\\a\\b"),
    ],
)
def test_a_cmd_file_is_read_by_cmd_exe_and_its_rules(
    argument: str, written: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SYSTEMROOT", "W:")
    shell = os.path.join("W:", "System32", "cmd.exe")
    assert start.command_line("C:\\a b\\claude.CMD", ["--name", argument]) == (
        f'"{shell}" /e:ON /v:OFF /d /c ""C:\\a b\\claude.CMD" "--name" "{written}""'
    )


@pytest.mark.parametrize("sign", ["\n", "\r", "\0"])
def test_a_line_break_never_reaches_cmd_exe(sign: str) -> None:
    with pytest.raises(ValueError, match="Umbruch"):
        start.command_line("claude.cmd", [f"a{sign}b"])


class Desk:
    """Der Ordner des Büros, ein Projekt und ein Programm an der Stelle von `claude`."""

    def __init__(self, root: Path) -> None:
        self.language = Language.GERMAN
        self.orders = OrderFiles(
            root / "Büro; mein" / "post", root / "Büro; mein" / "start", self.say
        )
        self.box = root / "Büro; mein" / "post" / "k-1"
        self.box.mkdir(parents=True)
        self.project = root / "Übung & Spaß; neu"
        self.project.mkdir()
        # Ein Modul aus dem Projekt darf sich nie vor das von Python drängen.
        (self.project / "json.py").write_text("raise SystemExit(2)", encoding="utf-8")
        self.seen = root / "gesehen.json"
        self.claude = root / "claude.py"

    def say(self, wanted: Sentence) -> str:
        return speaking(self.language)(wanted)

    def behaves(self, code: str = "") -> None:
        self.claude.write_text(
            "import json, os, sys\n"
            "seen = [sys.argv[1:], os.getcwd(), sorted(os.environ)]\n"
            f"open({str(self.seen)!r}, 'w', encoding='utf-8').write(json.dumps(seen))\n{code}",
            encoding="utf-8",
        )

    def command(
        self,
        *arguments: str,
        program: str = sys.executable,
        resume: str | None = None,
        background: Background | None = None,
        fresh: str | None = None,
    ) -> list[str]:
        given, folder = [str(self.claude), *arguments], str(self.project)
        return self.orders.write("k-1", program, given, folder, resume, background, fresh)

    def run(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        environment = os.environ | {"CLAUDECODE": "1", "CLAUDE_CODE_ENTRYPOINT": "cli"}
        return subprocess.run(
            command, cwd=self.project, env=environment, capture_output=True, text=True, timeout=30
        )

    @property
    def window(self) -> Path:
        return self.box.parents[1] / "start" / "k-1.fenster"

    def launched(self) -> Launched:
        [found] = self.orders.launched()
        return found


LANGUAGES = pytest.mark.parametrize(
    ("language", "running", "missing"),
    [
        (
            Language.GERMAN,
            "Diese Session läuft schon in einem anderen Fenster. Hier startet sie nicht.\n",
            "{program} ließ sich in {folder} nicht starten: {why}\n",
        ),
        (
            Language.ENGLISH,
            "This session is already running in another window. It won't start here.\n",
            "{program} could not be started in {folder}: {why}\n",
        ),
    ],
)


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    desk = Desk(tmp_path)
    desk.behaves()
    return desk


def test_the_script_starts_claude_in_the_folder_with_a_clean_environment(desk: Desk) -> None:
    done = desk.run(desk.command("--name", 'Spiel; "ä" & %PATH%'))
    assert (done.returncode, done.stderr) == (0, "")
    arguments, folder, environment = json.loads(desk.seen.read_text(encoding="utf-8"))
    assert arguments == ["--name", 'Spiel; "ä" & %PATH%']
    assert Path(folder) == desk.project
    assert not [name for name in environment if name.startswith(("CLAUDECODE", "CLAUDE_CODE_"))]


def test_a_user_with_an_umlaut_and_a_space_in_the_name_gets_a_session(tmp_path: Path) -> None:
    """Alles, was das Büro schreibt, liegt unter seinem Namen: Skript, Briefkasten, Schloss."""
    desk = Desk(tmp_path / "Jörg Müßig" / "AppData")
    desk.behaves()
    done = desk.run(desk.command("--settings", str(desk.box), resume="0a-1"))
    assert (done.returncode, done.stderr) == (0, "")
    assert json.loads(desk.seen.read_text(encoding="utf-8"))[0] == ["--settings", str(desk.box)]


def test_the_window_closes_or_stays_as_claude_ended(desk: Desk) -> None:
    desk.behaves("raise SystemExit(7)")
    assert desk.run(desk.command()).returncode == 7


@LANGUAGES
def test_without_claude_the_window_says_so(
    desk: Desk,
    capsys: pytest.CaptureFixture[str],
    language: Language,
    running: str,
    missing: str,
) -> None:
    desk.language = language
    program = str(desk.project / "fehlt")
    *_, order = desk.command(program=program)
    assert start.main([order]) == 1
    why = os.strerror(errno.ENOENT)
    if sys.platform != "win32":  # Dort sagt es Windows mit eigenen Worten.
        said = missing.format(program=program, folder=desk.project, why=why)
        assert capsys.readouterr().err == said


@LANGUAGES
def test_a_session_runs_only_once_while_its_window_is_open(
    desk: Desk,
    capsys: pytest.CaptureFixture[str],
    language: Language,
    running: str,
    missing: str,
) -> None:
    desk.language = language
    assert not desk.orders.is_running("0a-1")
    desk.behaves("sys.stdout.write('da')\nsys.stdout.flush()\nsys.stdin.read()")
    command = desk.command(resume="0a-1")
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as window:
        assert window.stdout
        assert window.stdout.read(2) == b"da"
        assert desk.orders.is_running("0a-1")
        assert not desk.orders.is_running("0a-2")
        *_, order = desk.command(resume="0a-1")
        assert start.main([order]) == 1
        assert capsys.readouterr().err == running
    assert not desk.orders.is_running("0a-1")
    desk.behaves()
    assert start.main([order]) == 0


def test_the_office_sees_that_the_window_of_a_fresh_session_is_open(desk: Desk) -> None:
    desk.behaves("sys.stdout.write('da')\nsys.stdout.flush()\nsys.stdin.read()")
    command = desk.command(fresh="0a-1")
    assert not desk.orders.is_open("0a-1")
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as window:
        assert window.stdout
        assert window.stdout.read(2) == b"da"
        assert desk.orders.is_open("0a-1")
        # Nach `/clear` darf ihr erstes Gespräch in einem anderen Fenster weitergehen.
        assert not desk.orders.is_running("0a-1")
    assert not desk.orders.is_open("0a-1")


def has_window() -> bool:
    return sys.platform == "win32" and bool(ctypes.WinDLL("kernel32").GetConsoleWindow())


def test_in_the_background_the_script_says_which_window_is_its_own(desk: Desk) -> None:
    desk.behaves("sys.stdout.write('da')\nsys.stdout.flush()\nsys.stdin.read()")
    command = desk.command(background=UNSEEN)
    assert desk.launched() == Launched("k-1", "0a-1", BEGUN)
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as window:
        assert window.stdout
        assert window.stdout.read(2) == b"da"
        # Ein anderes Büro sieht dasselbe: Alles steht in der Datei. Nur Windows hat Fenster, und
        # in der CI hat dort auch die Konsole keines.
        own = desk.launched().window
        assert bool(own) == has_window()
        assert desk.launched() == Launched(
            "k-1", "0a-1", BEGUN, window=own, held=True, clears=True, leaves=True
        )
    assert desk.launched() == Launched("k-1", "0a-1", BEGUN, window=own, clears=True, leaves=True)
    _, _, environment = json.loads(desk.seen.read_text(encoding="utf-8"))
    assert "CLAUDE_CODE_DISABLE_TERMINAL_TITLE" in environment
    desk.orders.forget("k-1")
    desk.orders.forget("k-1")
    assert desk.orders.launched() == ()


def test_while_claude_runs_the_script_looks_for_requests_of_the_office(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Auf Linux hat es keinen Bildschirm, also tippt es nichts und sagt, warum."""
    done = desk.box / "geleert"
    desk.behaves(f"import time\nwhile not os.path.exists({str(done)!r}): time.sleep(0.01)")
    monkeypatch.setattr(start, "_LOOK_AGAIN", 0.01)
    (desk.box / "frei").touch()
    (desk.box / "sitzung").write_text("s-1", encoding="utf-8")
    (desk.box / "nachrichten").mkdir()
    wanted = {"id": "b-1", "sitzung": "s-1", "gesehen": time.time() + 60, "danach": None}
    (desk.box / "leeren").write_text(json.dumps(wanted), encoding="utf-8")
    *_, order = desk.command(background=UNSEEN)
    assert start.main([order]) == 0
    answer = json.loads(done.read_text(encoding="utf-8"))
    assert answer == {"id": "b-1", "ergebnis": "dialog"}


def test_without_a_role_claude_code_names_the_window(desk: Desk) -> None:
    assert start.environment({"hintergrund": {"titel": None}}).keys() >= {
        "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION"
    }
    desk.run(desk.command(background=replace(UNSEEN, title=None)))
    _, _, environment = json.loads(desk.seen.read_text(encoding="utf-8"))
    assert "CLAUDE_CODE_DISABLE_TERMINAL_TITLE" not in environment


def test_whoever_ends_without_an_error_leaves_no_word(
    desk: Desk, capsys: pytest.CaptureFixture[str]
) -> None:
    *_, order = desk.command(background=UNSEEN)
    assert start.main([order]) == 0
    assert (desk.launched().failed, capsys.readouterr().err) == (False, "")


def test_an_error_in_the_background_stays_to_be_read(desk: Desk) -> None:
    desk.behaves("raise SystemExit(7)")
    done = desk.run(desk.command(background=UNSEEN))
    assert (done.returncode, desk.launched().failed) == (7, True)
    assert UNSEEN.farewell in done.stderr


@pytest.mark.parametrize(("stays", "waits"), [((), 0), ((start.STAYS,), 1)])
def test_a_plain_console_stays_open_only_after_an_error(
    desk: Desk,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stays: tuple[str, ...],
    waits: int,
) -> None:
    """Windows Terminal hält sein Fenster selbst offen, und ein Klick hält dort niemanden an."""
    waited: list[int] = []
    clicks: list[int] = []
    console = {
        "stop_marking_by_click": lambda: clicks.append(1),
        "wait": lambda: waited.append(1),
    }
    monkeypatch.setattr(start, "own_console", lambda: console)
    *_, order = desk.command()
    assert (start.main([order, *stays]), waited, capsys.readouterr().err) == (0, [], "")
    desk.behaves("raise SystemExit(7)")
    assert (start.main([order, *stays]), len(waited)) == (7, waits)
    assert ("Mit der Eingabetaste" in capsys.readouterr().err) == bool(waits)
    assert len(clicks) == 2 * waits


def test_a_plain_console_stays_open_if_the_script_itself_fails(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    waited: list[int] = []
    console = {"stop_marking_by_click": lambda: None, "wait": lambda: waited.append(1)}
    monkeypatch.setattr(start, "own_console", lambda: console)
    *_, order = desk.command("a\nb", program="claude.cmd")
    assert (start.main([order, start.STAYS]), waited) == (1, [1])
    said = capsys.readouterr().err
    assert "Umbruch" in said
    assert "Mit der Eingabetaste" in said


def test_claude_is_looked_for_where_its_installers_put_it() -> None:
    home, roaming = Path("C:/Users/Jörg Müller"), "C:/Users/Jörg Müller/AppData/Roaming"
    assert usual_places(home, roaming, "D:/Lokal") == (
        home / ".local" / "bin" / "claude.exe",
        Path(roaming, "npm", "claude.cmd"),
        Path("D:/Lokal/Microsoft/WinGet/Links/claude.exe"),
    )
    assert usual_places(home, None, None) == (home / ".local" / "bin" / "claude.exe",)


def test_even_a_broken_order_does_not_vanish(
    desk: Desk, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Unter Windows wartet das Fenster, bis der Nutzer gelesen hat und Enter drückt.
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n"))
    *_, order = desk.command("a\nb", program="claude.cmd", background=UNSEEN)
    assert start.main([order]) == 1
    assert desk.launched().failed
    assert "Umbruch" in capsys.readouterr().err


@pytest.mark.parametrize("content", ['{"sitz', "[]\n", '{"fenster": "x"}\n'])
def test_what_nobody_can_read_still_counts_as_started(desk: Desk, content: str) -> None:
    desk.command(background=UNSEEN)
    desk.window.write_text(content, encoding="utf-8")
    written = BEGUN.timestamp()
    os.utime(desk.window, (written, written))
    assert desk.launched() == Launched("k-1", "", BEGUN)


def test_a_file_that_just_vanished_is_no_terminal(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.command(background=UNSEEN)

    def gone(*_: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(Path, "open", gone)
    assert desk.orders.launched() == ()
