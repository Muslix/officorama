"""Der Ordnerdialog von Windows, derselbe wie in VS Code (`IFileOpenDialog`)."""

import ctypes
from collections.abc import Callable
from ctypes import wintypes
from typing import Any

from officorama.buero.ports.attachments import FolderDialog

_DIALOG = "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"
_OPEN_DIALOG = "{D57C7288-D4AD-4768-BE02-9D969532D960}"
_IN_PROCESS = 1
_OWN_APARTMENT = 2
"""Fenster von COM brauchen einen Thread für sich."""
_FOLDERS_ONLY = 0x20 | 0x40 | 0x800
"""Ordner statt Dateien, nur solche mit einem Pfad, und nur vorhandene."""
_CANCELLED = 0x800704C7
_AS_PATH = 0x80058000
_POPUP = 0x80000000
_IN_FRONT = 0x8 | 0x80
"""Immer vorn und nicht in der Taskleiste."""


class _Guid(ctypes.Structure):
    _fields_ = (("bytes", ctypes.c_ubyte * 16),)


# Stellen der Methoden in `IFileOpenDialog` und `IShellItem`. Verschieben können sie sich nie.
_RELEASE = 2
_SHOW = 3
_SET_OPTIONS = 9
_GET_OPTIONS = 10
_SET_TITLE = 17
_GET_RESULT = 20
_GET_DISPLAY_NAME = 5


class WindowsFolderDialog(FolderDialog):
    def __init__(self, title: Callable[[], str]) -> None:
        self._title = title
        """Bei jedem Öffnen neu gefragt: Die Sprache kann inzwischen eine andere sein."""

    def choose(self) -> str | None:
        """Nur aus einem eigenen Thread: Hier laufen die Nachrichten des Fensters."""
        ole = ctypes.OleDLL("ole32")
        ole.CoInitializeEx(None, _OWN_APARTMENT)
        try:
            dialog = _created(ole)
            try:
                return _path(dialog) if _chosen(dialog, self._title()) else None
            finally:
                _release(dialog)
        finally:
            ctypes.WinDLL("ole32").CoUninitialize()


def _call(interface: ctypes.c_void_p, place: int, *arguments: tuple[Any, Any]) -> None:
    """Ruft eine Methode von COM auf, je Angabe Art und Wert. Scheitert sie, kommt `OSError`."""
    kinds = [kind for kind, _ in arguments]
    method = ctypes.WINFUNCTYPE(ctypes.HRESULT, *kinds)(place, "COM")
    method(interface, *(value for _, value in arguments))


def _release(interface: ctypes.c_void_p) -> None:
    ctypes.WINFUNCTYPE(wintypes.ULONG)(_RELEASE, "Release")(interface)


def _created(ole: ctypes.OleDLL) -> ctypes.c_void_p:
    kind, interface, dialog = _Guid(), _Guid(), ctypes.c_void_p()
    ole.CLSIDFromString(ctypes.c_wchar_p(_DIALOG), ctypes.byref(kind))
    ole.CLSIDFromString(ctypes.c_wchar_p(_OPEN_DIALOG), ctypes.byref(interface))
    ole.CoCreateInstance(
        ctypes.byref(kind), None, _IN_PROCESS, ctypes.byref(interface), ctypes.byref(dialog)
    )
    return dialog


def _chosen(dialog: ctypes.c_void_p, title: str) -> bool:
    options = wintypes.DWORD()
    _call(dialog, _GET_OPTIONS, (ctypes.POINTER(wintypes.DWORD), ctypes.byref(options)))
    _call(dialog, _SET_OPTIONS, (wintypes.DWORD, options.value | _FOLDERS_ONLY))
    _call(dialog, _SET_TITLE, (wintypes.LPCWSTR, title))
    user = ctypes.WinDLL("user32", use_last_error=True)
    owner = _owner(user)
    try:
        _call(dialog, _SHOW, (wintypes.HWND, owner))
    except OSError as error:
        if (error.winerror or 0) & 0xFFFFFFFF == _CANCELLED:
            return False
        raise
    finally:
        user.DestroyWindow(wintypes.HWND(owner))
    return True


def _owner(user: ctypes.WinDLL) -> int | None:
    """Ein unsichtbares Fenster, das immer vorn ist, und mit ihm sein Dialog. Sonst ginge er hinter
    dem Browser auf, denn der hat gerade den Fokus."""
    create = user.CreateWindowExW
    create.restype = wintypes.HWND
    create.argtypes = (
        *(wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD),
        *(ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int),
        *(wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID),
    )
    middle = [user.GetSystemMetrics(side) // 2 for side in (0, 1)]
    owner = create(_IN_FRONT, "STATIC", None, _POPUP, *middle, 0, 0, None, None, None, None)
    user.SetForegroundWindow(wintypes.HWND(owner))
    return owner


def _path(dialog: ctypes.c_void_p) -> str | None:
    item, name = ctypes.c_void_p(), wintypes.LPWSTR()
    _call(dialog, _GET_RESULT, (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(item)))
    try:
        kind = ctypes.POINTER(wintypes.LPWSTR)
        _call(item, _GET_DISPLAY_NAME, (wintypes.DWORD, _AS_PATH), (kind, ctypes.byref(name)))
        path = name.value
        ctypes.WinDLL("ole32").CoTaskMemFree(ctypes.cast(name, ctypes.c_void_p))
        return path
    finally:
        _release(item)
