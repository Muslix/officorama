"""Schaltet um, während das Büro zu ist, und schaltet zurück, wenn die andere Fassung nicht kommt.

    python -I -S switch.py <Datei mit dem Auftrag>

Das Büro startet es als eigenen Prozess und schließt sich dann. Es braucht nur die
Standardbibliothek: Weder an der alten noch an der neuen Fassung soll es hängen.

Bricht es irgendwo ab, gilt eine der beiden Fassungen ganz, denn umgeschaltet wird mit einer
einzigen Datei (`shared/pointer.py`), und die Daten der anderen liegen daneben.
Warum so: docs/adr/0058-fassungen.md
"""

import contextlib
import errno
import http.client
import json
import os
import sqlite3
import subprocess
import sys
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from threading import Thread
from typing import Any, BinaryIO

POINTER, STATE = "fassung.txt", "stand.json"
FULL = (errno.ENOSPC, errno.EDQUOT)
SUFFIXES = ("-shm", "-wal", "")
"""Was SQLite neben eine Datenbank legt, zieht mit ihr um."""
_FLAGS: int = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
    subprocess, "CREATE_NEW_PROCESS_GROUP", 0
)
_LOOK_AGAIN = 0.2

type Job = Mapping[str, Any]
type Swapped = list[tuple[str, str]]


def main(arguments: Sequence[str], parent: BinaryIO) -> int:
    with open(arguments[0], encoding="utf-8") as file:
        job = json.load(file)
    with (
        open(f"{arguments[0]}.log", "w", encoding="utf-8") as log,
        contextlib.redirect_stderr(log),
    ):
        return switch(job, parent)


def switch(job: Job, parent: BinaryIO) -> int:
    """0, wenn danach die neue läuft, sonst 1. Dann läuft die alte, und `stand.json` sagt, warum.

    `parent` endet, wenn es das alte Büro nicht mehr gibt.
    """
    if not has_ended(parent, job["geduld"]):
        # Geändert ist nichts, und das alte läuft weiter.
        note(job, job["vorher"] | {"meldung": told(job, "besetzt")})
        return 1
    swapped: Swapped = []
    why = "start"
    try:
        # Erst der Zeiger, dann die Daten: Ein Aufruf aus einer Sitzung öffnete sonst die
        # zurückgeholte Datei noch mit der neuen Fassung und baute sie gleich wieder um.
        point(job, job["nach"])
        if job["zurueck"]:
            fit(job, swapped)
        note(job, job["danach"] | {"meldung": told(job, None)})
        if comes_up(job, job["nach"]):
            return 0
    except Exception as error:
        why = "platz" if getattr(error, "errno", 0) in FULL else "daten"
        traceback.print_exc()
    # Nichts davon darf das andere aufhalten: Am Ende soll auf jeden Fall wieder ein Büro da sein.
    attempt(lambda: point(job, job["von"]))
    attempt(lambda: undo(swapped) if job["zurueck"] else fit(job, swapped))
    attempt(lambda: note(job, job["vorher"] | {"meldung": told(job, why)}))
    comes_up(job, job["von"])
    return 1


def has_ended(parent: BinaryIO, patience: float) -> bool:
    waiting = Thread(target=parent.read, daemon=True)
    waiting.start()
    waiting.join(patience)
    return not waiting.is_alive()


def attempt(step: Callable[[], None]) -> None:
    try:
        step()
    except Exception:
        traceback.print_exc()


def told(job: Job, why: str | None) -> dict[str, object]:
    """`grund` ist leer, wenn es geklappt hat."""
    versions = {"von": job["von"]["version"], "nach": job["nach"]["version"]}
    return {**versions, "zurueck": job["zurueck"], "grund": why}


def point(job: Job, version: Mapping[str, Any]) -> None:
    text = f"{version['name']}\r\n{version['ordner']}\r\n"
    replace_with(os.path.join(job["eigenes"], POINTER), text.encode())


def note(job: Job, state: Mapping[str, object]) -> None:
    text = json.dumps(state, ensure_ascii=False, indent=2)
    replace_with(os.path.join(job["fassungen"], STATE), text.encode())


def replace_with(path: str, data: bytes) -> None:
    """Ganz oder gar nicht."""
    draft = f"{path}.neu"
    with open(draft, "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    patiently(lambda: os.replace(draft, path))


# Daten


def layout_of(path: str) -> int | None:
    """Welchen Aufbau eine Datei hat; `None`, wenn es sie nicht gibt."""
    if not os.path.isfile(path):
        return None
    if path.endswith(".json"):
        # Was niemand versteht, bleibt, wie es ist: Auch die jetzige Fassung liest es nicht.
        unread = contextlib.suppress(ValueError, AttributeError, TypeError)
        with open(path, "rb") as file, unread:
            return int(json.loads(file.read()).get("fassung", 1))
        return None
    with closing(sqlite3.connect(path, timeout=10)) as file:
        return int(file.execute("PRAGMA user_version").fetchone()[0])


def unfit(own: str, folder: str, known: Mapping[str, int]) -> list[str]:
    """Welche Dateien die andere Fassung nicht versteht. `known` sagt, welchen Aufbau sie kennt.

    Steht in der Sicherung derselbe wie jetzt, hat sich seitdem nichts geändert.
    """
    found: list[str] = []
    for name, layout in known.items():
        now = layout_of(os.path.join(own, name))
        kept = os.path.join(folder, name)
        if now not in (None, layout) and os.path.isfile(kept) and now != layout_of(kept):
            found.append(name)
    return found


def fit(job: Job, swapped: Swapped) -> None:
    """Holt zurück, was die Fassung von damals sonst nicht lesen könnte, und nur das. Was jetzt
    gilt, bleibt daneben liegen. In `swapped` steht danach, was wohin umzog."""
    data = job["daten"]
    own, folder = job["eigenes"], data["ordner"]
    for name in unfit(own, folder, data["aufbau"]):
        path = os.path.join(own, name)
        fresh = f"{path}.zurueck"
        with open(os.path.join(folder, name), "rb") as kept:
            copy(kept.read, fresh)
        stem, ending = os.path.splitext(name)
        aside = os.path.join(folder, f"{stem}.danach{ending}")
        for suffix in SUFFIXES:
            if os.path.exists(path + suffix):
                move(path + suffix, aside + suffix)
                swapped.append((path + suffix, aside + suffix))
        move(fresh, path)


def undo(swapped: Swapped) -> None:
    """Als hätte es `fit` nie gegeben."""
    for path, _ in swapped:
        for suffix in SUFFIXES:
            if os.path.exists(path + suffix):
                os.remove(path + suffix)
    for path, aside in reversed(swapped):
        move(aside, path)


def copy(read: Callable[[int], bytes], path: str) -> None:
    with open(path, "wb") as file:
        while piece := read(1 << 20):
            file.write(piece)
        file.flush()
        os.fsync(file.fileno())


def move(path: str, target: str) -> None:
    patiently(lambda: os.replace(path, target))


def patiently(step: Callable[[], None], patience: float = 10) -> None:
    """Windows bewegt keine Datei, die gerade jemand liest."""
    ends = time.monotonic() + patience
    while True:
        try:
            return step()
        except PermissionError:
            if time.monotonic() > ends:
                raise
            time.sleep(0.05)


# Starten


def comes_up(job: Job, version: Mapping[str, Any]) -> bool:
    """Startet sie und wartet, bis sie antwortet. Kommt sie nicht, läuft danach nichts mehr."""
    try:
        process = start(version["befehl"], version["ordner"])
    except OSError:
        traceback.print_exc()
        return False
    # Wer mit 0 endet, lief: Der Nutzer hat das Büro gleich wieder geschlossen oder schon den
    # nächsten Wechsel bestellt. Den darf dieser hier nicht zurückdrehen.
    if answers(process, job["port"], job["geduld"]) or process.poll() == 0:
        return True
    stop(process)
    return False


def start(command: Sequence[str], folder: str) -> subprocess.Popen[bytes]:
    nothing = subprocess.DEVNULL
    return subprocess.Popen(  # noqa: S603 (Befehl kommt vom Büro)
        command, cwd=folder, stdin=nothing, stdout=nothing, stderr=nothing, creationflags=_FLAGS
    )


def stop(process: subprocess.Popen[bytes]) -> None:
    """Unter Windows nimmt der Starter aus `.venv` das eigentliche Python mit."""
    process.kill()
    process.wait(10)


def answers(process: subprocess.Popen[bytes], port: int, patience: float) -> bool:
    """Ob das Büro antwortet und seinen Stand zeigen kann. Auch ein anderes zählt: Hat der Nutzer
    gerade doppelt geklickt, war das schneller, und dieses hier ging gleich wieder."""
    ends = time.monotonic() + patience
    while not (well := is_well(port)) and process.poll() is None and time.monotonic() < ends:
        time.sleep(_LOOK_AGAIN)
    return well or is_well(port)


def is_well(port: int) -> bool:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        for path in ("/health", "/", "/api/stand"):
            connection.request("GET", path)
            answer = connection.getresponse()
            answer.read()
            if answer.status != 200:
                return False
    except OSError, http.client.HTTPException:
        return False
    finally:
        connection.close()
    return True


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], sys.stdin.buffer))
