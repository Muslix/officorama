"""Öffnet Dateien unter Windows so, dass andere sie weiter beschreiben, umbenennen und löschen.

Pythons `open` erlaubt den anderen nur Lesen und Schreiben. Solange es eine Datei offen hält,
scheitert jedes Umbenennen mit „wird von einem anderen Prozess verwendet“.
"""

import ctypes
import os
from ctypes import wintypes
from pathlib import Path
from typing import BinaryIO

_GENERIC_READ = 0x80000000
_SHARE_READ_WRITE_DELETE = 0x1 | 0x2 | 0x4
_OPEN_EXISTING = 3
_ATTRIBUTE_NORMAL = 0x80
_INVALID_HANDLE = ctypes.c_void_p(-1).value


def open_shared(path: Path) -> BinaryIO:
    """Nur zum Lesen, ohne jemanden zu sperren."""
    import msvcrt  # Gibt es nur auf Windows; das Modul selbst lässt sich überall laden.

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.restype = wintypes.HANDLE
    create.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    handle = create(
        str(path),
        _GENERIC_READ,
        _SHARE_READ_WRITE_DELETE,
        None,
        _OPEN_EXISTING,
        _ATTRIBUTE_NORMAL,
        None,
    )
    if handle == _INVALID_HANDLE:
        # Mit der Nummer von Windows wählt Python selbst `FileNotFoundError` oder `PermissionError`.
        raise OSError(
            None, ctypes.FormatError(ctypes.get_last_error()), str(path), ctypes.get_last_error()
        )
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY), "rb")
