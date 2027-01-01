"""Auf einem echten Windows: Sitzungen ohne Fenster, mit einem Ersatzprogramm an der Stelle von
Claude Code. Keine darf unbemerkt laufen, auch nicht, wenn das Büro neu beginnt oder abstürzt."""

import ctypes
import json
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from ctypes import wintypes
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psutil
import pytest

from officorama.sitzungen.domain.session import Session, Status
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.adapters.order_files import OrderFiles
from officorama.steuerung.adapters.start import beside
from officorama.steuerung.adapters.windows_terminals import WindowsTerminals
from officorama.steuerung.application.backstage import SILENT_AFTER, Backstage
from officorama.steuerung.domain.background import Terminals, Trouble
from officorama.steuerung.ports.terminals import Background
from tests.unit.language import german

pytestmark = pytest.mark.windows

TITLE = "Größe (Übung)"
_CLOSE_WINDOW, _CLOSE_BUTTON, _NOTHING = 0x10, 0xF060, 0xFFFFFFFF
_MENU_COMMAND, _MARK, _KEY_DOWN = 0x111, 0xFFF2, 0x100
"""Der Menüpunkt „Markieren“ der Konsole. Eine echte Maus kann ein Test nicht bewegen."""
_QUICK_EDIT, _EXTENDED = 0x40, 0x80
STAND_IN = """
import ctypes, json, os, sys, time
seen, end = sys.argv[1:3]
kernel = ctypes.WinDLL("kernel32")
title = ctypes.create_unicode_buffer(200)
kernel.GetConsoleTitleW(title, 200)
print("\\u273b \\u25cf \\u256d\\u2500\\u256e \\u00e4\\u00df", flush=True)
facts = {
    "pid": os.getpid(), "title": title.value, "codepage": kernel.GetConsoleOutputCP(),
    "size": list(os.get_terminal_size()), "environment": sorted(os.environ),
}
with open(seen + ".neu", "w", encoding="utf-8") as file:
    json.dump(facts, file)
os.replace(seen + ".neu", seen)
while not os.path.exists(end):
    time.sleep(0.05)
raise SystemExit(int(open(end).read()))
"""
PROMPT = """
import msvcrt, os, sys
seen, session = sys.argv[1:3]
other = os.path.exists(seen + ".anders")
typed, line = "", "\\u2500" * 60
def draw():
    top = "\\x1b[2J\\x1b[H\\u25cf Fertig."
    rows = [top, line, "> " + typed, line]
    if typed.startswith("/"):
        names = ["/context", typed] if other else [typed, "/context"]
        rows += ["  > " + names[0].ljust(26) + "Eins", "    " + names[1].ljust(26) + "Zwei"]
    print(*rows, sep="\\n", flush=True)
draw()
open(seen, "w").close()
while (sign := msvcrt.getwch()) != "\\r":
    typed = typed[:-1] if sign == "\\b" else typed + sign
    draw()
with open(seen, "w", encoding="utf-8") as file:
    file.write(typed)
if typed == "/clear":
    with open(session, "w", encoding="utf-8") as file:
        file.write("s-2")
typed = ""
draw()
while True:
    msvcrt.getwch()
"""
"""Zeichnet eine Eingabezeile wie Claude Code, darunter zu jedem Befehl die Liste mit Vorschlägen,
und hat nach `/clear` ein neues Gespräch. Gibt es die Datei mit `.anders`, ist etwas anderes
ausgewählt."""
COUNTER = """
import ctypes, json, msvcrt, os, sys, time
seen, end = sys.argv[1:3]
kernel = ctypes.WinDLL("kernel32")
kernel.GetStdHandle.restype = ctypes.c_void_p
keyboard, mode = ctypes.c_void_p(kernel.GetStdHandle(-10)), ctypes.c_uint()
kernel.GetConsoleMode(keyboard, ctypes.byref(mode))
found = mode.value
kernel.SetConsoleMode(keyboard, 0x208)
number, keys = 0, []
while not os.path.exists(end):
    number += 1
    print("Zeile", number, flush=True)
    while msvcrt.kbhit():
        keys.append(ord(msvcrt.getwch()))
    with open(seen + ".neu", "w", encoding="utf-8") as file:
        json.dump({"pid": os.getpid(), "number": number, "keys": keys, "mode": found}, file)
    try:
        os.replace(seen + ".neu", seen)
    except PermissionError:
        pass  # Der Test liest gerade.
    time.sleep(0.05)
"""
"""Schreibt und zählt ohne Pause und merkt sich jede Taste. Den Modus der Konsole setzt es wie
Claude Code; `mode` ist, was es vorfand."""
OFFICE = """
import sys, time
from datetime import datetime, UTC
from pathlib import Path
from officorama.shared.language import Language, speaking
from officorama.steuerung.adapters.order_files import OrderFiles
from officorama.steuerung.adapters.windows_terminals import WindowsTerminals
from officorama.steuerung.ports.terminals import Background
home, script, seen, end = sys.argv[1:]
background = Background("s-1", datetime.now(UTC), "Rolle", "Ende")
command = OrderFiles(Path(home, "post"), Path(home, "start"), speaking(Language.GERMAN)).write(
    "k-1", sys.executable, [script, seen, end], home, None, background
)
WindowsTerminals().open_hidden(command)
print("da", flush=True)
time.sleep(120)
"""


def until[T](look: Callable[[], T], what: str) -> T:
    end = time.monotonic() + 30
    while not (found := look()):
        assert time.monotonic() < end, what
        time.sleep(0.1)
    return found


class Pc:
    def __init__(self, home: Path) -> None:
        self.home, self.seen, self.end = home, home / "gesehen.json", home / "ende"
        self.script = home / "ersatz.py"
        self.script.write_text(STAND_IN, encoding="utf-8")
        (home / "post" / "k-1").mkdir(parents=True)
        self.orders = OrderFiles(home / "post", home / "start", german)
        self.terminals = WindowsTerminals()
        self.late = timedelta()
        self.office = self.open()

    def open(self) -> Backstage:
        """Ein neues Büro. Es weiß nur, was in den Dateien steht."""
        return Backstage(self.orders, self.terminals, lambda: datetime.now(UTC) + self.late)

    def start(self, *, hidden: bool = True) -> None:
        """Ohne `hidden` in der gewöhnlichen Konsole, die es ohne Windows Terminal gibt."""
        background = Background("s-1", datetime.now(UTC), TITLE, "Mit Eingabe geht es zu.")
        given = [str(self.script), str(self.seen), str(self.end)]
        folder = str(self.home)
        if hidden:
            command = self.orders.write("k-1", sys.executable, given, folder, None, background)
            self.terminals.open_hidden(command)
        else:
            command = self.orders.write("k-1", sys.executable, given, folder, None)
            self.terminals.open_console(command)

    def facts(self) -> dict[str, Any]:
        until(self.seen.exists, "Das Ersatzprogramm lief nicht an")
        return json.loads(self.seen.read_text(encoding="utf-8"))

    def look(self, *, listed: bool = True) -> Terminals:
        """`listed`: ob die Sitzung schon in der Sitzungsliste steht."""
        running = [self.session()] if listed else []
        return self.office.look(running, {})

    def session(self) -> Session:
        pid = self.facts()["pid"]
        return Session("s-1", pid, 1, TITLE, "", Status.BUSY, address=None, updated_ms=0)

    @property
    def window(self) -> int:
        [launched] = self.orders.launched()
        assert launched.window
        return launched.window

    @property
    def visible(self) -> bool | None:
        return self.terminals.is_visible(self.window)


@pytest.fixture
def pc(tmp_path: Path) -> Iterator[Pc]:
    yield Pc(tmp_path)
    for process in psutil.process_iter(["cmdline"]):
        if any(str(tmp_path) in part for part in process.info["cmdline"] or ()):
            process.kill()


def test_a_session_starts_without_a_window_and_is_shown_and_hidden(pc: Pc) -> None:
    pc.start()
    facts = pc.facts()
    [terminal] = pc.look().present.values()
    assert (terminal.id, terminal.visible, pc.office.hidden()) == ("k-1", False, 1)
    pc.office.show("k-1")
    assert (pc.visible, pc.office.hidden()) == (True, 0)
    pc.office.hide("k-1")
    assert pc.visible is False
    assert psutil.pid_exists(facts["pid"])
    # Endet sie von selbst, geht auch ihr Fenster.
    pc.end.write_text("0", encoding="utf-8")
    until(lambda: not pc.look(listed=False).ids() and not pc.orders.launched(), "Es blieb offen")


def test_the_window_can_be_read_and_has_no_way_to_end_the_session_by_mistake(pc: Pc) -> None:
    pc.start()
    facts = pc.facts()
    assert (facts["title"], facts["codepage"]) == (TITLE, 65001)
    assert facts["size"][0] >= 80
    assert "CLAUDE_CODE_DISABLE_TERMINAL_TITLE" in facts["environment"]
    assert "WT_SESSION" not in facts["environment"]
    user = ctypes.WinDLL("user32")
    user.GetSystemMenu.restype = wintypes.HMENU
    user.GetSystemMenu.argtypes = (wintypes.HWND, wintypes.BOOL)
    user.GetMenuState.restype = wintypes.UINT
    user.GetMenuState.argtypes = (wintypes.HMENU, wintypes.UINT, wintypes.UINT)
    assert user.GetMenuState(user.GetSystemMenu(pc.window, False), _CLOSE_BUTTON, 0) == _NOTHING


def test_a_new_office_finds_the_terminal_again(pc: Pc) -> None:
    pc.start()
    pc.facts()
    pc.office = pc.open()
    assert pc.office.show_all() == 1
    assert pc.visible is True
    pc.office = pc.open()
    assert pc.office.hide_all() == 1
    assert [each.visible for each in pc.look().present.values()] == [False]


def test_a_crashed_office_leaves_no_session_behind_unnoticed(pc: Pc) -> None:
    given = [str(pc.home), str(pc.script), str(pc.seen), str(pc.end)]
    with subprocess.Popen([sys.executable, "-c", OFFICE, *given], stdout=subprocess.PIPE) as office:
        assert office.stdout
        assert office.stdout.read(2) == b"da"
        pid = pc.facts()["pid"]
        office.kill()
    assert psutil.pid_exists(pid)
    assert [each.visible for each in pc.look().present.values()] == [False]
    pc.office.show("k-1")
    assert pc.visible is True


def test_a_session_that_dies_at_once_calls_and_keeps_its_window(pc: Pc) -> None:
    pc.end.write_text("3", encoding="utf-8")
    pc.start()
    until(lambda: pc.orders.launched()[0].failed, "Der Fehler wurde nicht gemeldet")
    terminal = pc.look(listed=False).calling["s-1"]
    assert (terminal.trouble, terminal.visible) == (Trouble.FAILED, False)
    pc.office.show("k-1")
    assert pc.visible is True
    # Jetzt darf er es schließen, auch mit dem X.
    user = ctypes.WinDLL("user32")
    user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    user.PostMessageW(pc.window, _CLOSE_WINDOW, 0, 0)
    until(lambda: not pc.look(listed=False).ids() and not pc.orders.launched(), "Es blieb offen")


def test_a_session_that_waits_for_an_answer_calls_after_fifteen_seconds(pc: Pc) -> None:
    """So sieht die Vertrauensfrage aus: Claude Code läuft, steht aber in keiner Liste."""
    pc.start()
    pc.facts()
    assert pc.look(listed=False).calling == {}
    pc.late = SILENT_AFTER
    terminal = pc.look(listed=False).calling["s-1"]
    assert (terminal.trouble, terminal.visible) == (Trouble.SILENT, False)
    assert pc.look().calling == {}


def counting(pc: Pc, *, hidden: bool = True) -> MailboxFolders:
    """Das zählende Programm läuft. Liefert die Briefkästen, in denen das Startskript berichtet."""
    pc.script.write_text(COUNTER, encoding="utf-8")
    pc.start(hidden=hidden)
    pc.facts()
    return MailboxFolders(pc.home / "post")


def number(pc: Pc) -> int:
    return until(lambda: _read_count(pc.seen), "Es zählt nicht")


def _read_count(path: Path) -> int:
    try:
        return json.loads(path.read_text(encoding="utf-8"))["number"]
    except OSError, ValueError:
        return 0  # Das Programm schreibt gerade.


@pytest.mark.parametrize("hidden", [True, False])
def test_a_window_the_office_opened_starts_without_quick_edit(pc: Pc, hidden: bool) -> None:
    """Damit beginnt ein Klick keine Markierung. Den Klick selbst prüft nur die Abnahme am PC: Die
    Konsole nimmt keinen an, den ein Test ihr schickt."""
    counting(pc, hidden=hidden)
    mode = pc.facts()["mode"]
    assert (mode & _QUICK_EDIT, mode & _EXTENDED) == (0, _EXTENDED)


def test_a_marking_stops_the_program_until_the_office_lifts_it(pc: Pc) -> None:
    folders = counting(pc)
    first = number(pc)
    until(lambda: number(pc) > first, "Es zählt nicht weiter")
    user = ctypes.WinDLL("user32")
    user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    assert user.PostMessageW(pc.window, _MENU_COMMAND, _MARK, 0)
    marking = until(lambda: folders.all()[0].marking, "Die Markierung wurde nicht gemeldet")
    stands = number(pc)
    time.sleep(1)
    assert number(pc) == stands
    assert marking
    folders.unmark("k-1", marking.id)
    until(lambda: number(pc) > stands, "Es läuft nicht weiter")
    until(lambda: folders.all()[0].marking is None, "Die Meldung blieb liegen")
    # Was die Markierung aufhob, kam im Programm nicht an.
    time.sleep(0.5)
    assert pc.facts()["keys"] == []


@pytest.mark.parametrize(
    ("taken", "lifted"),
    [((), False), ((_MENU_COMMAND,), False), ((_MENU_COMMAND, _KEY_DOWN), True)],
)
def test_what_windows_does_not_take_did_not_lift_the_marking(
    taken: tuple[int, ...], lifted: bool
) -> None:
    """Sonst verfiele die Bitte des Büros, und das Programm stünde weiter."""

    def post(_window: int, message: int, _what: int, _how: int) -> int:
        return message in taken

    unmark = beside("windows_own_console.py")["unmark"]
    unmark.__globals__["_user"] = SimpleNamespace(PostMessageW=post)
    assert unmark() is lifted


def asked(pc: Pc, order: str, answer: str) -> str:
    """Was das Startskript auf die Bitte antwortet, während das Ersatzprogramm läuft."""
    pc.script.write_text(PROMPT, encoding="utf-8")
    box, looked = pc.home / "post" / "k-1", datetime.now(UTC)
    (box / "nachrichten").mkdir()
    for name, text in (("sitzung", "s-1"), ("frei", "")):
        (box / name).write_text(text, encoding="utf-8")
    pc.end = box / "sitzung"
    pc.start()
    until(pc.seen.exists, "Das Ersatzprogramm lief nicht an")
    assert pc.visible is False
    wanted = {"id": "b-1", "sitzung": "s-1", "gesehen": looked.timestamp() + 1, "danach": None}
    (box / order).write_text(json.dumps(wanted), encoding="utf-8")
    until((box / answer).exists, "Es kam keine Antwort")
    assert not (box / "getippt").exists()
    return json.loads((box / answer).read_text(encoding="utf-8"))["ergebnis"]


both = pytest.mark.parametrize(
    ("order", "answer", "word"),
    [("leeren", "geleert", "/clear"), ("gehen", "gegangen", "/exit")],
)


@both
def test_the_start_script_types_and_sends_in_its_own_hidden_window(
    pc: Pc, order: str, answer: str, word: str
) -> None:
    """Es liest die Eingabezeile und die Liste darunter, und die Eingabetaste kommt an (ADR 0042,
    TB-175)."""
    assert asked(pc, order, answer) == "fertig"
    assert pc.seen.read_text(encoding="utf-8") == word


@both
def test_with_another_command_chosen_it_only_takes_its_word_out(
    pc: Pc, order: str, answer: str, word: str
) -> None:
    pc.seen.with_name(pc.seen.name + ".anders").touch()
    assert asked(pc, order, answer) == "dialog", word
    assert pc.seen.read_text(encoding="utf-8") == ""
