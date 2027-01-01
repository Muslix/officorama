"""Browser finden und starten, Fenster nach vorn holen, Meldung zeigen."""

import ctypes
import logging
import subprocess
import sys
import webbrowser
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

from officorama.programm.domain.window import TITLE, is_ours
from officorama.programm.ports.desktop import Desktop

if sys.platform == "win32":
    import winreg

logger = logging.getLogger(__name__)

_DEFAULT = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"
_PROGRAMS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
_CHROMIUM = "Chrome_WidgetWin_1"
"""Art der Fenster aller drei Browser. Der Explorer kann einen Ordner gleichen Namens zeigen."""
_RESTORE = 9
_WARNING_IN_FRONT = 0x30 | 0x10000


class WindowsDesktop(Desktop):
    def __init__(self) -> None:
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._visitor = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self._user.EnumWindows.argtypes = (self._visitor, wintypes.LPARAM)
        for name in ("GetClassNameW", "GetWindowTextW"):
            getattr(self._user, name).argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        for name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow"):
            getattr(self._user, name).argtypes = (wintypes.HWND,)
        self._user.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
        self._user.MessageBoxW.argtypes = (
            wintypes.HWND,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.UINT,
        )

    def default_browser(self) -> str:
        return _value(winreg.HKEY_CURRENT_USER, _DEFAULT, "ProgId")

    def find(self, program: str) -> Path | None:
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            path = Path(_value(root, rf"{_PROGRAMS}\{program}", "").strip('"'))
            if path.is_file():
                return path
        return None

    def run(self, program: Path, argument: str) -> None:
        nothing = subprocess.DEVNULL
        subprocess.Popen(  # noqa: S603 (Programm aus der Registry, Adresse von uns)
            [program, argument], stdin=nothing, stdout=nothing, stderr=nothing
        )

    def open_tab(self, address: str) -> None:
        webbrowser.open(address)

    def bring_to_front(self) -> bool:
        windows = self.windows()
        if not windows:
            return False
        if self._user.IsIconic(windows[0]):
            self._user.ShowWindow(windows[0], _RESTORE)
        if not self._user.SetForegroundWindow(windows[0]):
            logger.info("Windows lässt das Fenster nicht nach vorn, es blinkt in der Taskleiste")
        return True

    def windows(self) -> list[int]:
        """Die offenen Fenster des Büros, das oberste zuerst."""
        found: list[int] = []

        def look(window: int, _: int) -> bool:
            if (
                self._user.IsWindowVisible(window)
                and _text(self._user.GetClassNameW, window) == _CHROMIUM
                and is_ours(_text(self._user.GetWindowTextW, window))
            ):
                found.append(window)
            return True

        self._user.EnumWindows(self._visitor(look), 0)
        return found

    def complain(self, text: str) -> None:
        self._user.MessageBoxW(None, text, TITLE, _WARNING_IN_FRONT)


def _text(ask: Callable[..., int], window: int) -> str:
    text = ctypes.create_unicode_buffer(300)
    ask(window, text, len(text))
    return text.value


def _value(root: int, key: str, name: str) -> str:
    try:
        with winreg.OpenKey(root, key) as opened:
            return str(winreg.QueryValueEx(opened, name)[0])
    except OSError:
        return ""
