"""Läuft nur auf dem PC: öffnet den echten Explorer und schließt sein Fenster wieder."""

import ctypes
import sys
import time
from pathlib import Path

import pytest

from officorama.mediathek.adapters.windows_explorer import WindowsExplorer

pytestmark = pytest.mark.windows

if sys.platform == "win32":
    from ctypes import wintypes

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.FindWindowW.restype = wintypes.HWND
    user.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
    user.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user.PostMessageW.argtypes = (
        *(wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
    )

CLOSE = 0x10


def windows_of(folder: str) -> list[int]:
    """Fenster des Explorers, die mit diesem Ordner beginnen. Windows 11 hängt etwas an."""
    found: list[int] = []

    def visit(window: int, _: int) -> bool:
        kind, title = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(300)
        user.GetClassNameW(wintypes.HWND(window), kind, 64)
        user.GetWindowTextW(window, title, 300)
        if kind.value == "CabinetWClass" and title.value.startswith(folder):
            found.append(window)
        return True

    visitor = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows(visitor(visit), 0)
    return found


def test_it_opens_the_folder_of_a_file_with_spaces_and_commas(tmp_path: Path) -> None:
    folder = tmp_path / "Häfen, Größen & mehr"
    folder.mkdir()
    file = folder / "Kran, neu (1).png"
    file.write_bytes(b"x")
    WindowsExplorer().show(file)
    end = time.monotonic() + 30
    while not (found := windows_of(folder.name)):
        assert time.monotonic() < end, "Der Explorer kam nicht."
        time.sleep(0.1)
    for window in found:
        user.PostMessageW(window, CLOSE, 0, 0)


def test_a_file_that_is_gone_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(OSError, match=r".*"):
        WindowsExplorer().show(tmp_path / "weg" / "kran.png")
