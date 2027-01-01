"""Läuft nur auf dem PC: öffnet den echten Ordnerdialog."""

import ctypes
import sys
import time
from collections.abc import Callable
from pathlib import Path
from threading import Thread

import pytest

from officorama.buero.adapters.windows_folder_dialog import WindowsFolderDialog

pytestmark = pytest.mark.windows

if sys.platform == "win32":
    from ctypes import wintypes

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.FindWindowW.restype = user.GetDlgItem.restype = wintypes.HWND
    user.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
    user.GetDlgItem.argtypes = (wintypes.HWND, ctypes.c_int)
    user.IsWindowVisible.argtypes = (wintypes.HWND,)
    user.PostMessageW.argtypes = (
        *(wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
    )
    user.SetDlgItemTextW.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.LPCWSTR)

TITLE = "Folder for a new office"
"""Wie ihn die Seite nennt, wenn sie Englisch spricht."""
FOLDER_FIELD = 1152
"""Das Feld „Ordner“ im Dialog. Die Nummer ist seit Windows Vista dieselbe."""
OK = 1
CANCEL = 2
COMMAND = 0x111


def until[T](found: Callable[[], T | None]) -> T:
    end = time.monotonic() + 30
    while not (value := found()):
        assert time.monotonic() < end, "Der Dialog kam nicht."
        time.sleep(0.05)
    return value


def dialog() -> int | None:
    window = user.FindWindowW("#32770", TITLE)
    return window if window and user.IsWindowVisible(window) else None


def press(button: int, before: Callable[[int], object] = lambda _: None) -> str | None:
    """Öffnet den Dialog, tut `before` und drückt den Knopf, bis er zu ist."""
    answers: list[str | None] = []
    # Ein Thread, auf den niemand wartet: Ein Dialog, den der Test nicht findet, hielte ihn auf.
    Thread(
        target=lambda: answers.append(WindowsFolderDialog(lambda: TITLE).choose()), daemon=True
    ).start()
    window = until(dialog)
    before(window)

    def pressed() -> bool:
        # Ist der Dialog schon zu, aber seine Antwort noch nicht da, gibt es den Knopf nicht mehr.
        if handle := user.GetDlgItem(window, button):
            user.PostMessageW(window, COMMAND, button, handle)
        time.sleep(0.2)
        return bool(answers)

    until(pressed)
    return answers[0]


def test_the_chosen_folder_comes_back_and_nothing_after_cancelling(tmp_path: Path) -> None:
    folder = tmp_path / "Häfen & Größen" / "Mein schöner Hafen"
    folder.mkdir(parents=True)

    def type_the_path(window: int) -> None:
        until(lambda: user.GetDlgItem(window, FOLDER_FIELD))
        assert user.SetDlgItemTextW(window, FOLDER_FIELD, str(folder))

    chosen = press(OK, type_the_path)
    assert chosen is not None
    assert Path(chosen).samefile(folder)
    assert press(CANCEL) is None
