"""In welchem Fenster laufen diese Prozesse? Ein eigener kurzer Prozess, der das nachsieht.

    python -I -S windows_consoles.py <Nummer>...

Windows verrät das Fenster einer Konsole nur dem, der an ihr hängt, und jeder Prozess hat höchstens
eine. Das Büro gäbe dafür seine eigene her, deshalb fragt dieses Skript. Es schreibt je Prozess eine
Zeile „Nummer Fenster“.
"""

import ctypes
import sys
from collections.abc import Sequence
from ctypes import wintypes

_ROOT_OWNER = 3


def main(processes: Sequence[str]) -> int:
    kernel, user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
    kernel.GetConsoleWindow.restype = user.GetAncestor.restype = wintypes.HWND
    kernel.AttachConsole.argtypes = (wintypes.DWORD,)
    user.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
    user.IsWindowVisible.argtypes = (wintypes.HWND,)
    found: list[str] = []
    kernel.FreeConsole()
    for process in processes:
        if not kernel.AttachConsole(int(process)):
            continue  # Eben beendet, oder er läuft mit mehr Rechten.
        # Hinter Windows Terminal steckt ein unsichtbares Fenster. Dem gehört das sichtbare.
        window = user.GetAncestor(kernel.GetConsoleWindow(), _ROOT_OWNER)
        kernel.FreeConsole()
        if window and user.IsWindowVisible(window):
            found.append(f"{process} {window}")
    sys.stdout.write("\n".join(found))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
