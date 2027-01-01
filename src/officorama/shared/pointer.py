"""`fassung.txt`: welche Fassung des Programms gilt (docs/adr/0058-fassungen.md).

Zeile 1 ist ihr Name für „Officorama starten.bat“, nur ASCII, Zeile 2 ihr Ordner. Fehlt die Datei,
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


PACKAGES = ("officorama", "teambuero")
"""So heißt das Paket, und so hieß es bis zum 31.12.2026. Der neue Name zählt zuerst: Den alten gibt
es daneben noch als Brücke (docs/adr/0088-bruecke-vom-alten-namen.md)."""


def package_in(folder: str) -> str | None:
    """Unter welchem Namen sich die Fassung in diesem Ordner starten lässt."""
    for name in PACKAGES:
        if os.path.isfile(os.path.join(folder, "src", name, "main.py")):
            return name
    return None


def folder_in_force(own: str) -> str | None:
    """`None`, wenn niemand etwas gesagt hat oder es sie nicht mehr gibt."""
    try:
        lines = Path(own, NAME).read_text(encoding="utf-8").splitlines()
    except OSError, UnicodeDecodeError:
        return None
    return lines[1] if len(lines) > 1 and package_in(lines[1]) else None


def follow(own: str, module: str) -> None:
    """Gilt eine andere Fassung als diese, führt sie `module` von dort aus und kehrt nicht zurück:
    `module` endet mit `SystemExit`. Sein Name beginnt hinter dem des Pakets."""
    folder = folder_in_force(own)
    if folder is None or os.path.samefile(os.path.join(folder, "src"), SOURCES):
        return
    package = package_in(folder)
    for name in [each for each in sys.modules if each.partition(".")[0] in PACKAGES]:
        del sys.modules[name]
    sys.path.insert(0, os.path.join(folder, "src"))
    runpy.run_module(f"{package}.{module}", run_name="__main__")
