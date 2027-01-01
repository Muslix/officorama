"""Terminals im Hintergrund: Keine Sitzung läuft unbemerkt, kein fremdes Fenster verschwindet."""

from datetime import timedelta
from pathlib import Path

import pytest

from officorama.sitzungen.domain.session import Session
from officorama.steuerung.application.backstage import MISSED_FOR, SILENT_AFTER, Backstage
from officorama.steuerung.domain.background import Terminal, Terminals, Trouble
from officorama.steuerung.domain.launch import NoWindowError
from officorama.steuerung.domain.post import Mailbox
from officorama.steuerung.ports.terminals import Background
from tests.claude import BEGIN, FakeClaude
from tests.unit.terminals import FakeOrders, FakeTerminals

WINDOW = 70


class Scene:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.computer = FakeTerminals()
        self.orders = FakeOrders()
        self.mailboxes: dict[int, Mailbox] = {}
        self.open()

    def open(self) -> None:
        """Startet das Büro, auch noch einmal."""
        self.backstage = Backstage(self.orders, self.computer, self.claude.clock)

    def starts(self, mailbox: str = "k-1", session: str = "s-1", window: int = WINDOW) -> None:
        self.orders.write(
            mailbox, "", [], "", None, Background(session, self.claude.now, "Spiel", "Ende")
        )
        self.computer.consoles[window] = False
        self.orders.reports(mailbox, window=window, held=True)

    def look(self) -> Terminals:
        everybody: list[Session] = [
            each for each in self.claude.running() if each.pid in self.claude.processes
        ]
        return self.backstage.look(everybody, self.mailboxes)


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return Scene(tmp_path)


def test_a_session_in_the_background_is_found_and_shown(scene: Scene) -> None:
    scene.starts()
    assert scene.look() == Terminals({}, {})  # Sie braucht noch einen Augenblick.
    pid = scene.claude.session("s-1", "Spiel").pid
    assert scene.look() == Terminals({pid: Terminal("k-1", False, BEGIN)}, {})
    assert scene.backstage.hidden() == 1
    scene.backstage.show("k-1")
    assert (scene.computer.consoles, scene.computer.front) == ({WINDOW: True}, WINDOW)
    assert scene.look().present[pid].visible is True
    scene.backstage.hide("k-1")
    assert scene.backstage.hidden() == 1


def test_a_new_office_finds_everybody_again(scene: Scene) -> None:
    scene.starts()
    pid = scene.claude.session("s-1", "Spiel").pid
    scene.open()
    assert scene.look().present[pid].visible is False
    assert (scene.backstage.show_all(), scene.backstage.show_all()) == (1, 0)
    assert scene.computer.consoles == {WINDOW: True}
    assert (scene.backstage.hide_all(), scene.computer.consoles) == (1, {WINDOW: False})


def test_after_clear_the_terminal_is_the_same(scene: Scene) -> None:
    scene.starts()
    session = scene.claude.session("s-1", "Spiel")
    scene.look()
    session.clears("s-2")
    assert scene.look().present[session.pid].id == "k-1"
    # Ein neues Büro kennt den Prozess nicht. Der Briefkasten sagt es ihm.
    scene.open()
    scene.mailboxes = {session.pid: Mailbox("k-1", BEGIN)}
    assert scene.look().present[session.pid].id == "k-1"


def test_somebody_in_another_window_has_no_terminal_of_ours(scene: Scene) -> None:
    scene.starts()
    other = scene.claude.session("s-1", "Spiel")
    scene.mailboxes = {other.pid: Mailbox("k-9", BEGIN)}
    assert scene.look().present == {}


def test_whoever_does_not_answer_calls_after_fifteen_seconds(scene: Scene) -> None:
    scene.starts()
    scene.claude.now += SILENT_AFTER - timedelta(seconds=1)
    assert scene.look().calling == {}
    scene.claude.now += timedelta(seconds=1)
    assert scene.look().calling == {"s-1": Terminal("k-1", False, BEGIN, Trouble.SILENT)}
    pid = scene.claude.session("s-1", "Spiel").pid
    assert scene.look().calling == {}
    # Endet sie und das Fenster bleibt, zählt die Zeit von da an.
    del scene.claude.processes[pid]
    assert scene.look() == Terminals({}, {})
    scene.claude.now += SILENT_AFTER
    assert scene.look().calling["s-1"].since == BEGIN + SILENT_AFTER


def test_an_error_calls_at_once(scene: Scene) -> None:
    scene.starts()
    scene.orders.reports("k-1", failed=True)
    assert scene.look().calling == {"s-1": Terminal("k-1", False, BEGIN, Trouble.FAILED)}
    # Der Nutzer hat es gelesen und zugemacht.
    del scene.computer.consoles[WINDOW]
    scene.orders.reports("k-1", held=False)
    assert scene.look() == Terminals({}, {})
    assert scene.orders.background == {}


def test_after_a_second_try_only_the_second_counts(scene: Scene) -> None:
    """Dasselbe Gespräch noch einmal, und das Fenster mit dem ersten Fehler ist noch offen."""
    scene.starts("k-2")
    scene.claude.now += timedelta(seconds=5)
    scene.starts("k-1", window=WINDOW + 1)
    # In der Reihenfolge ihrer zufälligen Namen, wie im Ordner.
    scene.orders.background = dict(sorted(scene.orders.background.items()))
    for mailbox in ("k-1", "k-2"):
        scene.orders.reports(mailbox, failed=True)
    shown = scene.look().calling["s-1"]
    assert (shown.id, shown.trouble, shown.is_lost) == ("k-1", Trouble.FAILED, True)


def test_a_terminal_that_never_opened_is_named_for_a_while(scene: Scene) -> None:
    scene.starts()
    scene.orders.reports("k-1", window=None, held=False)
    scene.claude.now += SILENT_AFTER
    assert scene.look().calling == {"s-1": Terminal("k-1", None, BEGIN, Trouble.MISSING)}
    assert scene.backstage.hidden() == 0
    with pytest.raises(NoWindowError):
        scene.backstage.show("k-1")
    scene.claude.now = BEGIN + MISSED_FOR
    assert scene.look() == Terminals({}, {})
    with pytest.raises(NoWindowError):
        scene.backstage.hide("k-1")


def test_without_the_script_its_session_keeps_the_window(scene: Scene) -> None:
    """Jemand hat nur das Startskript abgeschossen. Claude läuft in dem Fenster weiter."""
    scene.starts()
    session = scene.claude.session("s-1", "Spiel")
    scene.look()
    scene.orders.reports("k-1", held=False)
    scene.open()
    assert scene.look().present[session.pid] == Terminal("k-1", False, BEGIN)
    session.quits()
    # Die Nummer kann jetzt einem fremden Fenster gehören.
    assert scene.look() == Terminals({}, {})
    assert scene.orders.background == {}


def test_a_number_of_a_window_given_away_is_never_touched(scene: Scene) -> None:
    scene.starts()
    scene.orders.reports("k-1", held=False)
    assert scene.backstage.hidden() == scene.backstage.show_all() == 0
    with pytest.raises(NoWindowError):
        scene.backstage.hide("k-1")
    assert scene.computer.consoles == {WINDOW: False}


def test_whoever_no_office_shows_gets_the_window_back(scene: Scene) -> None:
    scene.starts()
    scene.starts("k-2", "s-2", 80)
    scene.starts("k-3", "s-3", 90)
    scene.claude.session("s-1", "Spiel")
    scene.claude.session("s-2", "Grafik")
    # `k-3` startet noch und hat Zeit, sich zu melden.
    scene.backstage.reveal_strangers(scene.look(), {"k-1"})
    assert scene.computer.consoles == {WINDOW: False, 80: True, 90: False}
