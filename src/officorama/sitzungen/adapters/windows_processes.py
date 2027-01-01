"""Lebt der Prozess mit dieser Nummer, und seit wann?

Fragt nur nach den Nummern aus der Sitzungsliste, das kostet Mikrosekunden. Die Startzeit ist
dieselbe Zahl wie `procStart` dort; über psutil wäre sie gerundet.
"""

import ctypes
from ctypes import wintypes

_QUERY_LIMITED_INFORMATION = 0x1000
"""Reicht auch für Prozesse, die mit mehr Rechten laufen."""
_STILL_ACTIVE = 259


class WindowsProcesses:
    def __init__(self) -> None:
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        self._kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        self._kernel.GetExitCodeProcess.argtypes = (
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        )
        self._kernel.GetProcessTimes.argtypes = (
            wintypes.HANDLE,
            *(ctypes.POINTER(wintypes.FILETIME),) * 4,
        )

    def started(self, pid: int) -> int | None:
        handle = self._kernel.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        try:
            # Solange ihn jemand offen hält, lässt sich auch ein beendeter Prozess noch öffnen.
            code = wintypes.DWORD()
            if not self._kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                return None
            created, *others = (wintypes.FILETIME() for _ in range(4))
            times = (ctypes.byref(time) for time in (created, *others))
            if code.value != _STILL_ACTIVE or not self._kernel.GetProcessTimes(handle, *times):
                return None
            return (created.dwHighDateTime << 32) | created.dwLowDateTime
        finally:
            self._kernel.CloseHandle(handle)
