"""Sitzungen starten, fortsetzen und ihr Fenster zeigen, ohne je eine zweimal laufen zu lassen."""

from datetime import timedelta
from itertools import count
from pathlib import Path

import pytest

from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.application.running import RunningSessions
from officorama.steuerung.application.launching import OPENING, Launcher
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.launch import (
    NetworkFolderError,
    NoClaudeError,
    NoWindowError,
    StillRunningError,
    UnclearSessionsError,
    WindowOpenError,
)
from officorama.steuerung.domain.models import PRESET
from tests.claude import PROJECT, FakeClaude
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.terminals import FakeOrders, FakeTerminals


class Scene:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.post = FakeMailboxes()
        self.terminals = FakeTerminals()
        self.orders = FakeOrders()
        secrets = count(1)
        self.launcher = Launcher(
            Steering(self.post, FakeEnclosures(), self.claude.clock, lambda: f"k-{next(secrets)}"),
            self.terminals,
            self.orders,
            RunningSessions(RegistryFiles(self.claude.registry), self.claude).read,
            self.claude.clock,
        )

    @property
    def nothing_happened(self) -> bool:
        return not (
            self.terminals.opened
            or self.terminals.hidden
            or self.orders.background
            or self.post.boxes
        )


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return Scene(tmp_path)


def test_a_new_session_starts_in_the_folder_with_its_own_mailbox(scene: Scene) -> None:
    scene.launcher.start(PROJECT, PRESET, "Spiel (Mein Spiel)")
    [(mailbox, program, arguments, folder, resume)] = scene.orders.written
    assert (mailbox, program, folder, resume) == ("k-1", "claude.exe", PROJECT, None)
    assert arguments[:2] == ["--name", "Spiel (Mein Spiel)"]
    assert "[Büro k-2]" in arguments[-1]
    [opened] = scene.terminals.opened
    assert opened[opened.index("--title") + 1] == "Spiel (Mein Spiel)"
    assert opened[opened.index("--startingDirectory") + 1] == PROJECT
    assert opened[-2:] == ["starte", "k-1"]
    assert set(scene.post.boxes) == {"k-1"}


@pytest.mark.parametrize("resume", [None, "s-1"])
def test_in_the_background_no_window_opens(scene: Scene, resume: str | None) -> None:
    own = None if resume else "s-9"
    scene.launcher.start(PROJECT, PRESET, "Spiel", resume, own, farewell="Ende")
    assert (scene.terminals.hidden, scene.terminals.opened) == ([["starte", "k-1"]], [])
    assert scene.orders.farewells == ["Ende"]
    [launched] = scene.orders.launched()
    assert (launched.id, launched.session) == ("k-1", resume or own)
    assert launched.begun == scene.claude.now


def test_an_ended_session_goes_on_and_keeps_its_name(scene: Scene) -> None:
    scene.claude.session("s-1", "Spiel").quits()
    scene.launcher.start(PROJECT, PRESET, resume="s-1")
    [(_, _, arguments, _, resume)] = scene.orders.written
    assert (list(arguments[:2]), resume) == (["--resume", "s-1"], "s-1")
    assert "--name" not in arguments
    [opened] = scene.terminals.opened
    assert "--title" not in opened  # Dort steht, wie Claude Code sie nennt.


def test_a_running_session_never_goes_on_a_second_time(scene: Scene) -> None:
    scene.claude.session("s-1", "Von Hand gestartet")
    assert scene.launcher.running() == {"s-1"}
    with pytest.raises(StillRunningError):
        scene.launcher.start(PROJECT, PRESET, resume="s-1")
    assert scene.nothing_happened


@pytest.mark.parametrize("others", [0, 1])
def test_nothing_goes_on_while_a_running_session_may_be_missing(scene: Scene, others: int) -> None:
    """Etwa nach einem Update von Claude Code, und das Büro hat eben erst begonnen."""
    scene.claude.session("s-1", "Von Hand gestartet").garbles('{"prozess": 1}')
    for number in range(others):
        scene.claude.session(f"o-{number}", "Schon lange da")
    with pytest.raises(UnclearSessionsError):
        scene.launcher.running()
    for session in ("s-1", "s-2"):
        with pytest.raises(UnclearSessionsError):
            scene.launcher.start(PROJECT, PRESET, resume=session)
    assert scene.nothing_happened
    # Neu beginnen geht: Das ist nie ein zweites Mal dasselbe Gespräch.
    scene.launcher.start(PROJECT, PRESET, "Spiel (Mein Spiel)")
    assert len(scene.terminals.opened) == 1


def test_a_session_whose_entry_is_being_written_still_runs(scene: Scene) -> None:
    session = scene.claude.session("s-1", "Von Hand gestartet")
    assert scene.launcher.running() == {"s-1"}
    session.garbles()
    assert scene.launcher.running() == {"s-1"}
    with pytest.raises(StillRunningError):
        scene.launcher.start(PROJECT, PRESET, resume="s-1")
    assert scene.nothing_happened


def test_what_broke_when_the_pc_crashed_can_go_on(scene: Scene) -> None:
    session = scene.claude.session("s-1", "Spiel")
    session.garbles("\0\0\0")
    session.quits()
    scene.launcher.start(PROJECT, PRESET, resume="s-1")
    assert len(scene.terminals.opened) == 1


def test_a_second_click_finds_the_session_already_starting(scene: Scene) -> None:
    """Sie steht noch nicht in der Sitzungsliste, und ihr Fenster ist noch nicht offen."""
    scene.launcher.start(PROJECT, PRESET, resume="s-1")
    with pytest.raises(StillRunningError):
        scene.launcher.start(PROJECT, PRESET, resume="s-1")
    scene.claude.now += OPENING - timedelta(seconds=1)
    with pytest.raises(StillRunningError):
        scene.launcher.start(PROJECT, PRESET, resume="s-1")
    assert len(scene.terminals.opened) == 1
    # Ging dort etwas schief, darf der Nutzer es noch einmal versuchen.
    scene.claude.now += timedelta(seconds=1)
    scene.launcher.start(PROJECT, PRESET, resume="s-1")
    assert len(scene.terminals.opened) == 2


def test_in_the_background_a_failed_start_can_be_repeated_at_once(scene: Scene) -> None:
    def resumes() -> None:
        scene.launcher.start(PROJECT, PRESET, resume="s-1", farewell="Ende")

    resumes()
    with pytest.raises(StillRunningError):  # Es geht vielleicht gerade erst auf.
        resumes()
    [first] = scene.orders.background
    scene.orders.reports(first, window=7, held=True, failed=True)
    resumes()
    [_, second] = scene.orders.background
    with pytest.raises(StillRunningError):  # Der alte Fehler gilt nicht für den neuen Versuch.
        resumes()
    scene.orders.forget(second)  # Auch das zweite ist zu, und das Büro hat es gesehen.
    resumes()
    assert len(scene.terminals.hidden) == 3


def test_an_open_window_keeps_its_session_even_for_a_new_office(scene: Scene) -> None:
    """Etwa solange Claude dort fragt, ob es dem Ordner trauen darf, oder nach `/clear`."""
    scene.orders.locked = {"s-1"}
    with pytest.raises(WindowOpenError):
        scene.launcher.start(PROJECT, PRESET, resume="s-1")
    assert scene.nothing_happened
    scene.launcher.start(PROJECT, PRESET, resume="s-2")
    assert len(scene.terminals.opened) == 1


def test_without_claude_nothing_starts(scene: Scene) -> None:
    scene.terminals.program = None
    with pytest.raises(NoClaudeError):
        scene.launcher.start(PROJECT, PRESET, "Spiel")
    assert scene.nothing_happened


@pytest.mark.parametrize("farewell", [None, "Ende"])
@pytest.mark.parametrize("broken", ["orders", "terminals"])
def test_a_failed_start_leaves_nothing_behind(
    scene: Scene, broken: str, farewell: str | None
) -> None:
    fake = scene.orders if broken == "orders" else scene.terminals
    fake.fails = PermissionError()
    with pytest.raises(PermissionError):
        scene.launcher.start(PROJECT, PRESET, resume="s-1", farewell=farewell)
    assert scene.nothing_happened
    fake.fails = None
    scene.launcher.start(PROJECT, PRESET, resume="s-1")
    assert len(scene.terminals.opened) == 1


def test_without_windows_terminal_a_plain_console_opens(scene: Scene) -> None:
    scene.terminals.has_windows_terminal = False
    scene.launcher.start(PROJECT, PRESET, "Spiel")
    assert (scene.terminals.opened, scene.terminals.consoles_opened) == ([], [["starte", "k-1"]])
    assert scene.post.boxes


def test_claude_from_npm_does_not_start_on_a_network_path(scene: Scene) -> None:
    """`cmd.exe` wechselte sonst still nach `C:\\Windows`, und Claude arbeitete dort."""
    share = "\\\\server\\projekte\\Hafen"
    scene.terminals.program = "C:\\npm\\claude.CMD"
    with pytest.raises(NetworkFolderError):
        scene.launcher.start(share, PRESET, "Spiel")
    assert scene.nothing_happened
    scene.launcher.start("Z:\\projekte\\Hafen", PRESET, "Spiel")
    scene.terminals.program = "C:\\claude.exe"
    scene.launcher.start(share, PRESET, "Spiel")
    assert len(scene.terminals.opened) == 2


def test_the_window_comes_to_the_front(scene: Scene) -> None:
    spiel, grafik = scene.claude.session("s-1", "Spiel"), scene.claude.session("s-2", "Grafik")
    scene.terminals.places = {spiel.pid: 7, grafik.pid: 8}
    assert scene.launcher.show("s-2") is False
    assert scene.terminals.front == 8


def test_a_shared_window_is_named_as_such(scene: Scene) -> None:
    spiel, grafik = scene.claude.session("s-1", "Spiel"), scene.claude.session("s-2", "Grafik")
    scene.terminals.places = {spiel.pid: 7, grafik.pid: 7}
    assert scene.launcher.show("s-1") is True
    assert scene.terminals.front == 7


def test_twice_open_the_latest_window_counts(scene: Scene) -> None:
    first = scene.claude.session("s-1", "Spiel")
    scene.claude.now += timedelta(seconds=5)
    second = scene.claude.session("s-1", "Spiel")
    scene.terminals.places = {first.pid: 7, second.pid: 8}
    scene.launcher.show("s-1")
    assert scene.terminals.front == 8


@pytest.mark.parametrize("session", ["s-1", "s-9"])
def test_without_a_window_nothing_comes(scene: Scene, session: str) -> None:
    scene.claude.session("s-1", "Spiel")
    with pytest.raises(NoWindowError):
        scene.launcher.show(session)
    assert scene.terminals.front is None
