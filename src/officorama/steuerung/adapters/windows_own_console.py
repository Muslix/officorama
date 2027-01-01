"""Richtet die Konsole her, in der eine Sitzung im Hintergrund läuft (ADR 0037).

`start.py` lädt diese Datei mit `runpy`: Es läuft ohne das Paket, nur mit der Standardbibliothek.
Was hier nicht gelingt, ist nur weniger schön. Darum prüft es fast nichts nach.
"""

import ctypes
import msvcrt
import sys
from ctypes import wintypes

_UTF_8 = 65001
_READ_AND_WRITE, _SHARED, _EXISTING = 0xC0000000, 0x3, 3
_FONTS = ("Cascadia Mono", "Consolas")
"""Die erste bringt Windows 11 mit, die zweite jedes Windows. Beide haben Rahmen und Blöcke."""
_HEIGHT = 18
"""In Pixeln bei 100 % Anzeige."""
_NORMAL_DPI = 96
_TRUETYPE, _WEIGHT = 0x36, 400
_COLUMNS, _ROWS, _REMEMBERED = 120, 36, 9000
_COLOURS = (
    *(0x0C0C0C, 0x0037DA, 0x13A10E, 0x3A96DD, 0xC50F1F, 0x881798, 0xC19C00, 0xCCCCCC),
    *(0x767676, 0x3B78FF, 0x16C60C, 0x61D6D6, 0xE74856, 0xB4009E, 0xF9F1A5, 0xF2F2F2),
)
"""Als RGB, dieselben wie im Windows Terminal („Campbell“)."""
_CLOSE = 0xF060
_QUICK_EDIT, _INSERT, _EXTENDED = 0x40, 0x20, 0x80
"""`_QUICK_EDIT`: Ein Klick ins Fenster beginnt eine Markierung. Ohne `_EXTENDED` ändert sich daran
nichts."""
_SELECTING, _MOUSE_DOWN = 0x1, 0x8
_MENU_COMMAND, _MARK = 0x111, 0xFFF2
_KEY_DOWN, _ESCAPE = 0x100, 0x1B
_KEY_EVENT, _BACKSPACE, _RETURN = 0x1, 0x08, 0x0D


class _Font(ctypes.Structure):
    _fields_ = (
        ("size", wintypes.ULONG),
        ("index", wintypes.DWORD),
        ("dimensions", wintypes._COORD),  # pyright: ignore[reportPrivateUsage]
        ("family", wintypes.UINT),
        ("weight", wintypes.UINT),
        ("name", wintypes.WCHAR * 32),
    )


class _Screen(ctypes.Structure):
    _fields_ = (
        ("size", wintypes.ULONG),
        ("buffer", wintypes._COORD),  # pyright: ignore[reportPrivateUsage]
        ("cursor", wintypes._COORD),  # pyright: ignore[reportPrivateUsage]
        ("attributes", wintypes.WORD),
        ("window", wintypes.SMALL_RECT),
        ("largest", wintypes._COORD),  # pyright: ignore[reportPrivateUsage]
        ("popup", wintypes.WORD),
        ("fullscreen", wintypes.BOOL),
        ("colours", wintypes.COLORREF * 16),
    )


class _Key(ctypes.Structure):
    _fields_ = (
        ("down", wintypes.BOOL),
        ("repeated", wintypes.WORD),
        ("key", wintypes.WORD),
        ("scan", wintypes.WORD),
        ("sign", wintypes.WCHAR),
        ("control", wintypes.DWORD),
    )


class _Input(ctypes.Structure):
    """`INPUT_RECORD`. Von allem, was darin stehen könnte, ist `_Key` das größte."""

    _fields_ = (("kind", wintypes.WORD), ("key", _Key))


class _Selection(ctypes.Structure):
    _fields_ = (
        ("flags", wintypes.DWORD),
        ("anchor", wintypes._COORD),  # pyright: ignore[reportPrivateUsage]
        ("area", wintypes.SMALL_RECT),
    )


_kernel, _user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
_kernel.GetConsoleWindow.restype = _kernel.CreateFileW.restype = wintypes.HANDLE
_kernel.SetConsoleTitleW.argtypes = (wintypes.LPCWSTR,)
_kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel.GetConsoleMode.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
_kernel.SetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
_kernel.GetConsoleSelectionInfo.argtypes = (ctypes.POINTER(_Selection),)
_kernel.ReadConsoleOutputCharacterW.argtypes = (
    *(wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD),
    wintypes._COORD,  # pyright: ignore[reportPrivateUsage]
    ctypes.POINTER(wintypes.DWORD),
)
_kernel.WriteConsoleInputW.argtypes = (
    *(wintypes.HANDLE, ctypes.POINTER(_Input), wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
)
_user.GetSystemMenu.restype = wintypes.HMENU
_user.GetSystemMenu.argtypes = (wintypes.HWND, wintypes.BOOL)
_user.DeleteMenu.argtypes = (wintypes.HMENU, wintypes.UINT, wintypes.UINT)
_user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_user.GetDpiForWindow.argtypes = (wintypes.HWND,)
for _name in ("SetCurrentConsoleFontEx", "GetCurrentConsoleFontEx"):
    getattr(_kernel, _name).argtypes = (wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(_Font))
for _name in ("SetConsoleScreenBufferInfoEx", "GetConsoleScreenBufferInfoEx"):
    getattr(_kernel, _name).argtypes = (wintypes.HANDLE, ctypes.POINTER(_Screen))


def prepare(title: str | None) -> int:
    """Liefert die Nummer des Fensters."""
    window: int = _kernel.GetConsoleWindow() or 0
    if title:
        _kernel.SetConsoleTitleW(title)
    _kernel.SetConsoleCP(_UTF_8)
    _kernel.SetConsoleOutputCP(_UTF_8)
    # Das X beendete die Sitzung. Abfangen lässt es sich nicht, aber wegnehmen.
    _user.DeleteMenu(_user.GetSystemMenu(window, False), _CLOSE, 0)
    screen = _open("CONOUT$")
    try:
        _choose_font(screen, window)
        _choose_size_and_colours(screen)
    finally:
        _kernel.CloseHandle(screen)
    stop_marking_by_click()
    return window


def wait() -> None:
    """Bis der Nutzer gelesen hat, was schiefging. Dann darf er es auch mit dem X schließen."""
    _user.GetSystemMenu(_kernel.GetConsoleWindow(), True)
    while msvcrt.kbhit():  # Was er noch für die Sitzung tippte, zählt nicht.
        msvcrt.getwch()
    sys.stdin.readline()


def rows() -> list[str]:
    """Was gerade in diesem Fenster steht, auch wenn es versteckt ist. Leer, wenn es nicht zu lesen
    ist."""
    screen = _open("CONOUT$")
    try:
        now = _Screen(ctypes.sizeof(_Screen))
        if not _kernel.GetConsoleScreenBufferInfoEx(screen, ctypes.byref(now)):
            return []
        # Beim Lesen gehört die letzte Zeile noch dazu.
        shown = range(now.window.Top, now.window.Bottom + 1)
        return [_row(screen, y, now.buffer.X) for y in shown]
    finally:
        _kernel.CloseHandle(screen)


def marked() -> bool:
    """Ob in diesem Fenster gerade etwas markiert ist. So lange steht das Programm darin still."""
    return bool(_selection() & _SELECTING)


def unmark() -> bool:
    """Hebt die Markierung auf. `False`, solange der Nutzer sie noch mit der Maus zieht oder Windows
    die Bitte nicht annahm: Dann bleibt sie liegen, und in einer Sekunde geht es noch einmal.

    `Esc` allein könnte Claude Code erreichen, wenn der Nutzer sie im selben Augenblick selbst
    aufhebt, und dort bräche es einen Zug ab. Darum zuerst der Menüpunkt „Markieren“: Danach ist
    sicher etwas markiert, und so lange behält die Konsole jede Taste für sich.
    """
    if _selection() & _MOUSE_DOWN:
        return False
    window = _kernel.GetConsoleWindow()
    return bool(
        _user.PostMessageW(window, _MENU_COMMAND, _MARK, 0)
        and _user.PostMessageW(window, _KEY_DOWN, _ESCAPE, 1)
    )


def _selection() -> int:
    now = _Selection()
    return now.flags if _kernel.GetConsoleSelectionInfo(ctypes.byref(now)) else 0


def stop_marking_by_click() -> None:
    """Nur in diesem Fenster. Claude Code setzt den Modus später selbst, aber ohne `_EXTENDED`: Dann
    lässt Windows diese Schalter, wie sie sind."""
    keyboard, mode = _open("CONIN$"), wintypes.DWORD()
    try:
        if _kernel.GetConsoleMode(keyboard, ctypes.byref(mode)):
            wanted = (mode.value | _EXTENDED | _INSERT) & ~_QUICK_EDIT
            _kernel.SetConsoleMode(keyboard, wanted)
    finally:
        _kernel.CloseHandle(keyboard)


def _row(screen: int, y: int, columns: int) -> str:
    text, read = ctypes.create_unicode_buffer(columns + 1), wintypes.DWORD()
    start = wintypes._COORD(0, y)  # pyright: ignore[reportPrivateUsage]
    _kernel.ReadConsoleOutputCharacterW(screen, text, columns, start, ctypes.byref(read))
    return "".join(text[: read.value])


def type(text: str) -> None:
    """Als Tastendrücke in die eigene Konsole, egal welches Fenster vorn ist."""
    _press([(0, sign) for sign in text])


def enter() -> None:
    _press([(_RETURN, "\r")])


def erase() -> None:
    """Die Rücktaste, ein Zeichen."""
    _press([(_BACKSPACE, "\b")])


def _press(keys: list[tuple[int, str]]) -> None:
    events = (_Input * (2 * len(keys)))(
        *(
            _Input(_KEY_EVENT, _Key(down, 1, key, 0, sign, 0))
            for key, sign in keys
            for down in (True, False)
        )
    )
    keyboard = _open("CONIN$")
    try:
        _kernel.WriteConsoleInputW(keyboard, events, len(events), ctypes.byref(wintypes.DWORD()))
    finally:
        _kernel.CloseHandle(keyboard)


def _open(name: str) -> int:
    """`CONIN$` oder `CONOUT$`: immer die Konsole, in der dieses Skript selbst läuft."""
    return _kernel.CreateFileW(name, _READ_AND_WRITE, _SHARED, None, _EXISTING, 0, None)


def _choose_font(screen: int, window: int) -> None:
    height = _HEIGHT * (_user.GetDpiForWindow(window) or _NORMAL_DPI) // _NORMAL_DPI
    for name in _FONTS:
        font = _Font(ctypes.sizeof(_Font), 0, (0, height), _TRUETYPE, _WEIGHT, name)
        _kernel.SetCurrentConsoleFontEx(screen, False, ctypes.byref(font))
        _kernel.GetCurrentConsoleFontEx(screen, False, ctypes.byref(font))
        if font.name == name:
            return


def _choose_size_and_colours(screen: int) -> None:
    now = _Screen(ctypes.sizeof(_Screen))
    if not _kernel.GetConsoleScreenBufferInfoEx(screen, ctypes.byref(now)):
        return
    columns, rows = min(_COLUMNS, now.largest.X), min(_ROWS, now.largest.Y)
    now.buffer = (columns, _REMEMBERED)
    # Beim Schreiben zählen rechts und unten anders als beim Lesen: Sie gehören nicht mehr dazu.
    now.window = (0, 0, columns, rows)
    now.colours = tuple(_as_bgr(each) for each in _COLOURS)
    _kernel.SetConsoleScreenBufferInfoEx(screen, ctypes.byref(now))


def _as_bgr(colour: int) -> int:
    return (colour & 0xFF) << 16 | colour & 0xFF00 | colour >> 16
