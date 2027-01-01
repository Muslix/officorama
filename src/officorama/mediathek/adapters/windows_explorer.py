"""Zeigt eine Datei im Explorer. Ohne Shell und ohne Befehlszeile: `explorer /select,…` verstünde
Pfade mit Leerzeichen und Kommas je nach Schreibweise falsch."""

import ctypes
from ctypes import wintypes
from pathlib import Path

from officorama.mediathek.ports.explorer import Explorer

_OWN_APARTMENT = 2


class WindowsExplorer(Explorer):
    def show(self, file: Path) -> None:
        """Aus jedem Thread, der COM nicht schon anders benutzt."""
        ole, shell = ctypes.OleDLL("ole32"), ctypes.WinDLL("shell32", use_last_error=True)
        ole.CoInitializeEx(None, _OWN_APARTMENT)
        try:
            create = shell.ILCreateFromPathW
            create.argtypes, create.restype = (wintypes.LPCWSTR,), ctypes.c_void_p
            item = create(str(file))
            if not item:
                raise FileNotFoundError(str(file))
            try:
                # Ohne einzelne Dateien markiert er das, worauf `item` zeigt, in seinem Ordner.
                select = ctypes.OleDLL("shell32").SHOpenFolderAndSelectItems
                select.argtypes = (
                    *(ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.DWORD),
                )
                select(item, 0, None, 0)
            finally:
                shell.ILFree.argtypes, shell.ILFree.restype = (ctypes.c_void_p,), None
                shell.ILFree(item)
        finally:
            ctypes.WinDLL("ole32").CoUninitialize()
