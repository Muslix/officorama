"""Die Anzeigesprache von Windows. Nicht das Format für Datum und Zahlen: Das ist oft anders."""

import ctypes
import locale


def windows_language() -> str:
    """Etwa `de_DE`; leer, wenn Python sie nicht kennt."""
    number: int = ctypes.WinDLL("kernel32").GetUserDefaultUILanguage()
    return locale.windows_locale.get(number & 0xFFFF, "")
