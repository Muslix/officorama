"""`fassung.txt`: welche Fassung des Programms gilt (docs/adr/0058-fassungen.md).

Zeile 1 ist ihr Name für `start_officorama.bat`, nur ASCII, Zeile 2 ihr Ordner. Fehlt die Datei,
gilt der Ordner, aus dem jemand startet. Eine laufende Sitzung kennt die Pfade der Fassung, die sie
startete. Darum sieht jeder Aufruf hier nach und reicht an die geltende weiter. Nur
Standardbibliothek: So braucht auch das Board einer Sitzung kein `.venv`.
"""

import os
import runpy
import sys
from pathlib import Path

NAME = "fassung.txt"
FOLDER = "fassungen"
"""Darin liegt je Fassung ein Ordner, der heißt wie sie."""
CHECKOUT = "-"
"""Zeile 1, wenn es keine von dort ist, sondern der Ordner, den der Nutzer selbst eingerichtet
hat."""
SOURCES = str(Path(__file__).parents[2])


PACKAGE = "officorama"


def folder_in_force(own: str) -> str | None:
    """`None`, wenn niemand etwas gesagt hat oder es sie nicht mehr gibt."""
    try:
        lines = Path(own, NAME).read_text(encoding="utf-8").splitlines()
    except OSError, UnicodeDecodeError:
        return None
    there = len(lines) > 1 and os.path.isfile(os.path.join(lines[1], "src", PACKAGE, "main.py"))
    return lines[1] if there else None


def follow(own: str, module: str) -> None:
    """Gilt eine andere Fassung als diese, führt sie `module` von dort aus und kehrt nicht zurück:
    `module` endet mit `SystemExit`. Sein Name beginnt hinter dem des Pakets."""
    folder = folder_in_force(own)
    if folder is None or os.path.samefile(os.path.join(folder, "src"), SOURCES):
        return
    for name in [each for each in sys.modules if each.partition(".")[0] == PACKAGE]:
        del sys.modules[name]
    sys.path.insert(0, os.path.join(folder, "src"))
    runpy.run_module(f"{PACKAGE}.{module}", run_name="__main__")
