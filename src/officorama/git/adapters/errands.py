"""Startet Programme, die länger brauchen, und beendet sie samt Kindern, wenn sie nicht sollen."""

import contextlib
import os
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryFile
from threading import Event
from typing import IO

import psutil

from officorama.shared.git_command import NO_WINDOW

_STEP = 0.05
"""Sekunden, bis es wieder nachsieht. So schnell wirkt „Abbrechen“."""
_LOOK = 1.0
"""So oft sieht es nach, was dazukam: neue Ausgabe und neue Kinder."""
_SESSION: Callable[[int], int] = getattr(os, "getsid", lambda _: 0)
"""Die gibt es unter Windows nicht."""


class SlowError(Exception):
    """Es hat zu lange gedauert und ist beendet."""


class StoppedError(Exception):
    """Jemand wollte es nicht mehr."""


@dataclass(frozen=True, slots=True)
class Said:
    code: int
    out: str
    err: str


def ask(
    command: Sequence[str],
    environment: Mapping[str, str],
    patience: float,
    stopped: Event | None = None,
) -> Said:
    """Wirft `OSError`, wenn es das Programm nicht gibt, sonst `SlowError` und `StoppedError`."""
    # Dateien statt Pipes, aus demselben Grund wie in `shared/git.py`.
    with TemporaryFile() as out, TemporaryFile() as err:
        process = subprocess.Popen(  # noqa: S603 (feste Befehle, keine Shell)
            command,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            creationflags=NO_WINDOW,
            env=environment,
        )
        code = _wait(process, patience, stopped or Event(), lambda: None)
        return Said(code, _read(out), _read(err))


def shell(
    command: str,
    folder: Path,
    output: Path,
    environment: Mapping[str, str],
    patience: float,
    stopped: Event,
    look: Callable[[], None],
) -> int:
    """Führt aus, was der Nutzer als Befehl eintrug, so wie seine Eingabeaufforderung es täte. Was
    der Befehl sagt, steht in `output`; `look` darf zwischendurch hineinsehen."""
    began = time.time()
    with output.open("wb") as out:
        process = subprocess.Popen(  # noqa: S602 (der Nutzer gibt den Befehl selbst ein)
            command,
            shell=True,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
            env=environment,
            start_new_session=True,  # Daran sind sie unter Linux zu erkennen, siehe `_left`.
        )
        return _wait(process, patience, stopped, look, began)


def _wait(
    process: subprocess.Popen[bytes],
    patience: float,
    stopped: Event,
    look: Callable[[], None],
    began: float | None = None,
) -> int:
    """Danach läuft nichts mehr davon, was hier zu finden ist. Mit `began` gehört dazu auch, was es
    selbst im Hintergrund ließ: Das hielte sonst Dateien im eigenen Worktree offen."""
    until = time.monotonic() + patience
    looked = 0.0
    family: set[psutil.Process] = set()
    try:
        while True:
            code = process.poll()
            now = time.monotonic()
            if code is not None:
                return code
            if stopped.is_set():
                raise StoppedError
            if now > until:
                raise SlowError
            if now - looked >= _LOOK:
                looked = now
                family |= _children(process)
                look()
            stopped.wait(_STEP)
    finally:
        family |= _children(process)
        if began is not None:
            family |= _left(process, family, began)
        _end(process, family)


def _children(process: subprocess.Popen[bytes]) -> set[psutil.Process]:
    with contextlib.suppress(psutil.Error):
        return set(psutil.Process(process.pid).children(recursive=True))
    return set()


def _left(
    process: subprocess.Popen[bytes], family: set[psutil.Process], began: float
) -> set[psutil.Process]:
    """Was noch läuft, obwohl der, der es startete, schon weg ist. Unter Windows nennt ein Prozess
    ihn weiter, unter Linux teilt er noch die Sitzung mit ihm. Unter Windows entgeht uns, wessen
    Vorgänger selbst nie zu sehen war."""
    parents = {process.pid, *(each.pid for each in family)}
    found: set[psutil.Process] = set()
    for each in psutil.process_iter():
        with contextlib.suppress(psutil.Error, OSError):
            # Nummern werden neu vergeben: Wer älter ist, gehört nicht dazu.
            theirs = each.create_time() >= began and each.ppid() in parents
            if theirs or _SESSION(each.pid) == process.pid:
                found.add(each)
    return found


def _end(process: subprocess.Popen[bytes], family: set[psutil.Process]) -> None:
    if process.poll() is None:
        process.kill()
    for child in family:
        with contextlib.suppress(psutil.Error):  # Es kann längst von selbst zu Ende sein.
            child.kill()
    psutil.wait_procs(family, timeout=2)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(2)


def _read(file: IO[bytes]) -> str:
    file.seek(0)
    return file.read().decode("utf-8", errors="replace")
