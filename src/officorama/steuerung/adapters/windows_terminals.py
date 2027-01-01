"""Terminals öffnen, auch unsichtbar, und das Fenster einer Sitzung finden, zeigen, verstecken."""

import ctypes
import os
import subprocess
from collections.abc import Collection, Mapping, Sequence
from ctypes import wintypes
from pathlib import Path

import psutil

from officorama.steuerung.adapters import windows_consoles
from officorama.steuerung.adapters.claude_setup import find_claude
from officorama.steuerung.adapters.hook_file import python
from officorama.steuerung.adapters.start import STAYS, cleaned
from officorama.steuerung.domain.launch import NoClaudeError, NoTerminalError
from officorama.steuerung.ports.terminals import Terminals

PATIENCE = 5
"""Sekunden, die das Nachsehen nach den Fenstern dauern darf."""
_NO_WINDOW = 0x08000000
_HIDE, _SHOW, _RESTORE = 0, 5, 9
_CONSOLE = "ConsoleWindowClass"
"""Art der klassischen Fenster. Hinter einem Reiter von Windows Terminal steckt ein anderes."""
_FOREIGN_TERMINAL = ("WT_SESSION", "WT_PROFILE_ID")
"""Erbte eine Sitzung sie, hielte sie ihr Fenster für Windows Terminal."""
_EXTENDED_STYLE = -20
_ALWAYS_ON_TOP = 0x8
_ON_TOP, _NOT_ON_TOP = -1, -2
_ONLY_THE_ORDER = 0x1 | 0x2 | 0x4000
"""Größe und Platz bleiben, und niemand wartet auf ein Fenster, das gerade hängt."""


class WindowsTerminals(Terminals):
    def __init__(self) -> None:
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._visitor = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self._user.EnumWindows.argtypes = (self._visitor, wintypes.LPARAM)
        self._user.GetForegroundWindow.restype = wintypes.HWND
        for name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow", "GetWindowTextLengthW"):
            getattr(self._user, name).argtypes = (wintypes.HWND,)
        self._user.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        self._user.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
        self._user.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
        self._user.GetWindowThreadProcessId.argtypes = (
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        )
        self._user.AttachThreadInput.argtypes = (wintypes.DWORD, wintypes.DWORD, wintypes.BOOL)
        self._user.SetWindowPos.argtypes = (
            *(wintypes.HWND, wintypes.HWND),
            *(ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT),
        )

    def claude(self) -> str:
        if found := find_claude(Path.home(), os.environ):
            return found
        raise NoClaudeError

    def open(self, arguments: Sequence[str]) -> None:
        nothing = subprocess.DEVNULL
        try:
            subprocess.Popen(  # noqa: S603 (die Angaben baut `terminal_arguments`)
                ["wt.exe", *arguments],  # noqa: S607 (liegt bei jedem Nutzer woanders)
                stdin=nothing,
                stdout=nothing,
                stderr=nothing,
                # Auch andere Reiter erben sie, wenn Windows Terminal damit erst startet.
                env=cleaned(os.environ),
            )
        except FileNotFoundError:
            raise NoTerminalError from None

    def open_console(self, command: Sequence[str]) -> None:
        subprocess.Popen(  # noqa: S603 (den Befehl baut `OrderFiles`)
            [*command, STAYS],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
            env=cleaned(os.environ),
        )

    def open_hidden(self, command: Sequence[str]) -> None:
        # Ein verstecktes Fenster übernimmt Windows Terminal nie, auch wenn es sonst alle bekommt.
        hidden = subprocess.STARTUPINFO(
            dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=subprocess.SW_HIDE
        )
        own = {name: v for name, v in cleaned(os.environ).items() if name not in _FOREIGN_TERMINAL}
        subprocess.Popen(  # noqa: S603 (den Befehl baut `OrderFiles`)
            command,
            creationflags=subprocess.CREATE_NEW_CONSOLE,
            startupinfo=hidden,
            env=own,
        )

    def is_visible(self, window: int) -> bool | None:
        kind = ctypes.create_unicode_buffer(len(_CONSOLE) + 2)
        self._user.GetClassNameW(window, kind, len(kind))
        return bool(self._user.IsWindowVisible(window)) if kind.value == _CONSOLE else None

    def set_visible(self, window: int, visible: bool) -> None:
        self._user.ShowWindow(window, _SHOW if visible else _HIDE)

    def windows(self, processes: Collection[int]) -> Mapping[int, int]:
        found = _of_consoles(processes)
        left = [process for process in processes if process not in found]
        owners = self._owners() if left else {}
        for process in left:
            # Etwa das Terminal in VS Code: Sein Fenster gehört einem Prozess weiter oben.
            above = next((each for each in _above(process) if each in owners), None)
            if above is not None:
                found[process] = owners[above]
        return found

    def bring_to_front(self, window: int) -> None:
        user = self._user
        if user.IsIconic(window):
            user.ShowWindow(window, _RESTORE)
        # Den Fokus darf nur weitergeben, wer ihn hat, und das ist gerade der Browser. Wer sich an
        # dessen Eingabe hängt, darf es auch.
        ours = self._kernel.GetCurrentThreadId()
        user.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, 0)
        front = user.GetWindowThreadProcessId(user.GetForegroundWindow(), None)
        attached = front != ours and user.AttachThreadInput(ours, front, True)
        try:
            if not user.GetWindowLongW(window, _EXTENDED_STYLE) & _ALWAYS_ON_TOP:
                # Obenauf liegt es so auch dann, wenn Windows den Fokus nicht hergibt.
                for place in (_ON_TOP, _NOT_ON_TOP):
                    user.SetWindowPos(window, place, 0, 0, 0, 0, _ONLY_THE_ORDER)
            user.SetForegroundWindow(window)
        finally:
            if attached:
                user.AttachThreadInput(ours, front, False)

    def _owners(self) -> dict[int, int]:
        """Je Prozess sein oberstes sichtbares Fenster mit einem Titel."""
        owners: dict[int, int] = {}

        def look(window: int, _: int) -> bool:
            if self._user.IsWindowVisible(window) and self._user.GetWindowTextLengthW(window):
                process = wintypes.DWORD()
                self._user.GetWindowThreadProcessId(window, ctypes.byref(process))
                owners.setdefault(process.value, window)
            return True

        self._user.EnumWindows(self._visitor(look), 0)
        return owners


def _of_consoles(processes: Collection[int]) -> dict[int, int]:
    command = [python(), "-I", "-S", windows_consoles.__file__, *map(str, processes)]
    try:
        done = subprocess.run(  # noqa: S603 (unser Skript, dahinter nur Zahlen)
            command,
            capture_output=True,
            text=True,
            timeout=PATIENCE,
            check=True,
            creationflags=_NO_WINDOW,
        )
    except subprocess.SubprocessError:
        return {}
    rows = (line.split() for line in done.stdout.splitlines())
    return {int(process): int(window) for process, window in rows}


def _above(process: int) -> list[int]:
    """Wer ihn gestartet hat, und wer den, der nächste zuerst. Der Explorer hat zwar Fenster, aber
    in keinem davon läuft eine Sitzung."""
    try:
        parents = psutil.Process(process).parents()
        return [parent.pid for parent in parents if parent.name().lower() != "explorer.exe"]
    except psutil.Error:
        return []
