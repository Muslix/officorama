"""Leert den Kontext der Sitzung, die im Fenster dieses Startskripts läuft, oder beendet sie: tippt
`/clear` oder `/exit` in die eigene Konsole (docs/adr/0042-frisch-weitermachen.md, 0049).

`start.py` lädt diese Datei mit `runpy` und sieht damit jede Sekunde nach, ob das Büro darum bittet.
Darum nutzt sie nur die Standardbibliothek und nichts aus dem Paket drumherum. Getippt wird nie
etwas anderes als diese beiden Wörter: Die Bitte nennt keinen Text. Im Zweifel tippt sie nichts.
"""

import json
import os
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

COMMAND = "/clear"
FAREWELL = "/exit"

ORDER = "leeren"
"""Schreibt das Büro: die Bitte, mit allem, was dabei gelten muss."""
ANSWER = "geleert"
"""Schreibt nur dieses Skript: was aus der Bitte wurde."""
LEAVE = "gehen"
"""Die Bitte, die Sitzung zu beenden. Eine eigene Datei: Skripte von früheren Starten kennen nur
`ORDER` und tippten dort `/clear`."""
LEFT = "gegangen"
AFTERWARDS = ".danach"
"""So endet die Nachricht, die erst nach dem Leeren zugestellt werden darf."""
TYPED = "getippt"
"""Schreibt nur dieses Skript: das Wort, das es tippte, solange es noch in der Eingabezeile stehen
kann. Nur daran erkennt es beim nächsten Versuch, dass es sein eigenes ist."""

# Dieselben Namen wie in `hook.py`. Ein Test hält sie gleich.
HOLD, FREE, INQUIRY, SESSION, WAITING, LOCK = (
    "hold",
    "frei",
    "rueckfrage",
    "sitzung",
    "nachrichten",
    "schloss",
)
_ASKS = ("freigabe", "antwort")
_QUIET = "-hinweis.txt"
"""So endet der Name eines stillen Hinweises. Er weckt niemanden, also hält er auch nichts auf."""

TOO_LATE_AFTER = 30.0
"""Sekunden. War der PC im Ruhezustand, gilt eine alte Bitte nicht mehr."""
SHOWS_WITHIN = 3.0
"""So schnell steht Getipptes in der Eingabezeile."""
CLEARS_WITHIN = 20.0
WAKES_WITHIN = 3.0
LOOK_AGAIN = 0.1

DONE = "fertig"
LATE, OTHER, BUSY, HELD, ASKING, POST, DIALOG, TEXT, NOTHING = (
    "zu_spaet",
    "andere_sitzung",
    "arbeitet",
    "hold",
    "rueckfrage",
    "post",
    "dialog",
    "text",
    "ohne_wirkung",
)
"""Warum nichts geschah. Nur bei `NOTHING` hat das Skript die Eingabetaste gedrückt."""

_RULE = "─" * 10
_FRAME = " \xa0│╭╮╰╯"
_POINTERS = ("❯", ">")

type Console = Mapping[str, Callable[..., Any]]
"""`rows()` liefert die sichtbaren Zeilen, `type(text)` tippt, `enter()` drückt die Eingabetaste,
`erase()` die Rücktaste. `marked()`: siehe `marking.py`."""


def look(folder: str, console: Console, only_one: Callable[[int], bool]) -> None:
    """Erfüllt neue Bitten. `only_one` nimmt das Schloss einer offenen Datei."""
    _disown(folder, console)
    _clear(folder, console, only_one)
    _leave(folder, console, only_one)


def _leave(folder: str, console: Console, only_one: Callable[[int], bool]) -> None:
    order = _order(folder, LEAVE)
    if order is None or _answered(folder, LEFT)[0] == order["id"]:
        return
    try:
        result = _attempt(folder, LEAVE, order, console, only_one)
    except OSError:
        result = OTHER
    _write(folder, LEFT, json.dumps({"id": order["id"], "ergebnis": result}))


def _order(folder: str, name: str) -> dict[str, Any] | None:
    try:
        order = json.loads(_read(folder, name))
        return order if order["id"] else None
    except OSError, ValueError, LookupError, TypeError:
        return None  # Keine da, oder das Büro schreibt sie gerade.


def _clear(folder: str, console: Console, only_one: Callable[[int], bool]) -> None:
    order = _order(folder, ORDER)
    if order is None:
        return
    known = order["id"]
    if _answered(folder, ANSWER) == (known, DONE):
        _send(folder, order["danach"])  # Falls die Datei eben noch gesperrt war.
        return
    if _answered(folder, ANSWER)[0] == known:
        return
    try:
        result = _attempt(folder, ORDER, order, console, only_one)
    except OSError:
        result = OTHER
    # Ist ihr Kontext schon leer, bleibt die Nachricht liegen: Sonst weckte sie niemand mehr.
    if result != DONE and order["danach"]:
        _drop(folder, order["danach"] + AFTERWARDS)
    _write(folder, ANSWER, json.dumps({"id": known, "ergebnis": result}))


def _attempt(
    folder: str,
    wish: str,
    order: Mapping[str, Any],
    console: Console,
    only_one: Callable[[int], bool],
) -> str:
    """`wish`: `ORDER` oder `LEAVE`, daran hängt das Wort."""
    if time.time() - _changed(folder, wish) > TOO_LATE_AFTER:
        return LATE
    command = FAREWELL if wish == LEAVE else COMMAND
    # Solange das Schloss gilt, stellt kein Hook etwas zu: Was der Nutzer jetzt noch schreibt,
    # wartet und kommt im neuen Gespräch an.
    with open(os.path.join(folder, LOCK), "ab") as lock:
        if not only_one(lock.fileno()):
            return POST
        # Ist dort etwas markiert, steht Claude Code still und läse das Wort erst irgendwann.
        if reason := _unfit(folder, order) or (DIALOG if console["marked"]() else None):
            return reason
        _take_back(folder, console)  # Vom letzten Versuch.
        before = typed(console["rows"]())
        if before is None:
            return DIALOG
        if before:
            return TEXT
        _write(folder, TYPED, command)
        console["type"](command)
        ready = _soon(lambda: _would_send(console["rows"](), command), SHOWS_WITHIN)
        # Inzwischen kann der Nutzer geschrieben oder die Bitte zurückgenommen haben.
        reason = _changed_since(folder, wish, order)
        if reason or not ready:
            # Tippt er in diesem Augenblick mit, steht etwas anderes da. Dann ist es seins.
            seen = typed(console["rows"]())
            _take_back(folder, console)
            return reason or (DIALOG if seen in (None, "", command) else TEXT)
        console["enter"]()
        if wish == LEAVE:
            # Ob sie wirklich ging, sieht das Büro: Mit ihr endet auch dieses Skript.
            sent = _soon(lambda: typed(console["rows"]()) != command, SHOWS_WITHIN)
        else:
            sent = _soon(lambda: _session(folder) not in ("", order["sitzung"]), CLEARS_WITHIN)
        if not sent:
            _take_back(folder, console)
            return NOTHING
        _drop(folder, TYPED)
        if wish == ORDER:
            _wake(folder, order["danach"])
        return DONE


def _changed_since(folder: str, wish: str, order: Mapping[str, Any]) -> str | None:
    try:
        return _unfit(folder, order) if _there(folder, wish) else OTHER
    except OSError:
        return OTHER


def _unfit(folder: str, order: Mapping[str, Any]) -> str | None:
    """Was sich geändert hat, seit das Büro zuletzt hinsah."""
    if _read(folder, SESSION) != order["sitzung"]:
        return OTHER
    if _there(folder, HOLD):
        return HELD
    if any(_there(folder, name) for name in _ASKS) or _size(folder, INQUIRY):
        return ASKING
    if not _there(folder, FREE) or _changed(folder, FREE) > order["gesehen"]:
        return BUSY
    waiting = os.listdir(os.path.join(folder, WAITING))
    return None if all(name.endswith(_QUIET) for name in waiting) else POST


def typed(rows: Sequence[str]) -> str | None:
    """Was in der Eingabezeile steht. `None`, wenn keine zu erkennen ist, etwa bei einem Dialog."""
    text, chosen = _prompt(rows)
    if text is None or chosen is None:
        return text
    # Die Liste der Befehle gehört zu dem, was gerade getippt wird. Alles andere ist ein Dialog.
    return text if text.startswith("/") and chosen.startswith("/") else None


def _would_send(rows: Sequence[str], command: str) -> bool:
    """Ob die Eingabetaste jetzt genau `command` abschickt: Ist in der Liste darunter etwas anderes
    ausgewählt, gälte sie dem."""
    text, chosen = _prompt(rows)
    return text == command and chosen in (None, command)


def _prompt(rows: Sequence[str]) -> tuple[str | None, str | None]:
    """Die Eingabezeile und das erste Wort dessen, was darunter ausgewählt ist.

    Sie steht zwischen den beiden letzten waagerechten Linien. Tippt jemand einen Befehl, klappt
    Claude Code darunter eine Liste auf, und auch deren gewählte Zeile beginnt mit einem Pfeil.
    """
    lines = [row.strip(_FRAME) for row in rows]
    rules = [place for place, line in enumerate(lines) if line.startswith(_RULE)]
    if len(rules) < 2:
        return None, None
    top, bottom = rules[-2:]
    inside, below = lines[top + 1 : bottom], lines[bottom + 1 :]
    if not inside or not inside[0].startswith(_POINTERS):
        return None, None
    chosen = [line[1:].split() for line in below if line.startswith(_POINTERS)]
    text = "\n".join([inside[0][1:], *inside[1:]]).strip()
    if not chosen:
        return text, None
    # Zwei Pfeile sind keine Liste, die wir kennen.
    return text, chosen[0][0] if len(chosen) == 1 and chosen[0] else ""


def _take_back(folder: str, console: Console) -> None:
    """Nimmt das eigene Wort wieder aus der Eingabezeile, Zeichen für Zeichen. Steht etwas anderes
    da, hat der Nutzer mitgetippt: Dann rührt es nichts mehr an."""
    word = _own_word(folder)
    if not word or typed(console["rows"]()) != word:
        return
    for length in reversed(range(len(word))):
        console["erase"]()
        if not _shows(console, word[:length]):
            return
    _drop(folder, TYPED)


def _shows(console: Console, text: str) -> bool:
    return _soon(lambda: typed(console["rows"]()) == text, SHOWS_WITHIN)


def _disown(folder: str, console: Console) -> None:
    """Was der Nutzer aus dem Wort gemacht hat, gehört ihm, auch wenn er später dasselbe tippt."""
    word = _own_word(folder)
    if not word:
        return
    seen = typed(console["rows"]())
    if seen is None or seen == word:
        return
    try:
        # Leer ist die Zeile vielleicht nur, weil Claude Code noch nicht so weit ist.
        if seen or time.time() - _changed(folder, TYPED) > TOO_LATE_AFTER:
            _drop(folder, TYPED)
    except OSError:
        return


def _own_word(folder: str) -> str:
    try:
        return _read(folder, TYPED)
    except OSError:
        return ""


def _wake(folder: str, letter: str | None) -> None:
    """Erst jetzt gilt die Nachricht. Windows sperrt Dateien manchmal kurz, etwa beim Prüfen auf
    Viren: Dann versucht es das noch einmal."""
    _soon(lambda: _is_free(folder), WAKES_WITHIN)
    _soon(lambda: _send(folder, letter), WAKES_WITHIN)


def _is_free(folder: str) -> bool:
    """Ein leeres Gespräch wartet immer auf eine Eingabe."""
    try:
        if not _there(folder, FREE):
            _write(folder, FREE, "")
    except OSError:
        return False
    return True


def _send(folder: str, letter: str | None) -> bool:
    """Umbenennen geht einmal, also kommt sie einmal an."""
    if letter is None or not _there(folder, letter + AFTERWARDS):
        return True
    try:
        os.replace(
            os.path.join(folder, letter + AFTERWARDS),
            os.path.join(folder, WAITING, letter + ".txt"),
        )
    except OSError:
        return False
    return True


def _session(folder: str) -> str:
    """Leer, solange der Hook die Datei gerade schreibt."""
    try:
        return _read(folder, SESSION)
    except OSError:
        return ""


def _soon(happened: Callable[[], bool], within: float) -> bool:
    until = time.monotonic() + within
    while not happened():
        if time.monotonic() > until:
            return False
        time.sleep(LOOK_AGAIN)
    return True


def _answered(folder: str, name: str) -> tuple[object, object]:
    """Welche Bitte zuletzt erledigt war, und wie. `name`: `ANSWER` oder `LEFT`."""
    try:
        answer = json.loads(_read(folder, name))
        return answer["id"], answer["ergebnis"]
    except OSError, ValueError:
        return None, None


def _there(folder: str, name: str) -> bool:
    return os.path.exists(os.path.join(folder, name))


def _changed(folder: str, name: str) -> float:
    return os.stat(os.path.join(folder, name)).st_mtime


def _size(folder: str, name: str) -> int:
    return os.path.getsize(os.path.join(folder, name)) if _there(folder, name) else 0


def _read(folder: str, name: str) -> str:
    with open(os.path.join(folder, name), "rb") as file:
        return file.read().decode("utf-8", "replace")


def _write(folder: str, name: str, text: str) -> None:
    with open(os.path.join(folder, name), "wb") as file:
        file.write(text.encode())


def _drop(folder: str, name: str) -> None:
    try:
        os.remove(os.path.join(folder, name))
    except OSError:
        return
