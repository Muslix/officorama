"""Sagt dem Büro, ob im Fenster dieses Startskripts etwas markiert ist, und hebt es auf Bitte auf
(docs/adr/0037-terminals-im-hintergrund.md, „Markierungen“).

Solange in einer klassischen Konsole etwas markiert ist, hält sie das Programm darin an. Claude Code
merkt davon nichts und meldet sich weiter als frei.

`start.py` lädt diese Datei mit `runpy` und sieht damit jede Sekunde nach. Darum nutzt sie nur die
Standardbibliothek und nichts aus dem Paket drumherum.
"""

import os
import time
from collections.abc import Callable, Mapping
from typing import Any

MARKED = "markiert"
"""Schreibt nur dieses Skript: die Kennung der Markierung, solange es sie gibt."""
UNMARK = "entmarken"
"""Schreibt das Büro: die Kennung der Markierung, die weg soll. Eine spätere gehört dem Nutzer."""


def look(folder: str, console: Mapping[str, Callable[..., Any]]) -> None:
    """`marked()` sagt, ob etwas markiert ist, `unmark()` hebt es auf und sagt, ob es das tat."""
    try:
        _look(folder, console)
    except OSError:
        return  # Windows sperrt Dateien manchmal kurz. In einer Sekunde noch einmal.


def _look(folder: str, console: Mapping[str, Callable[..., Any]]) -> None:
    known = _read(folder, MARKED)
    if not console["marked"]():
        for name in (MARKED, UNMARK):
            _drop(folder, name)
    elif not known:
        with open(os.path.join(folder, MARKED), "wb") as file:
            file.write(str(time.time_ns()).encode())
    elif _read(folder, UNMARK) == known and console["unmark"]():
        _drop(folder, UNMARK)


def _read(folder: str, name: str) -> str:
    try:
        with open(os.path.join(folder, name), "rb") as file:
            return file.read().decode("utf-8", "replace")
    except FileNotFoundError:
        return ""


def _drop(folder: str, name: str) -> None:
    path = os.path.join(folder, name)
    if os.path.exists(path):
        os.remove(path)
