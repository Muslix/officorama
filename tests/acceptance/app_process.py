"""Die App in einem eigenen Prozess, abgezweigt aus einem, der alles schon geladen hat.

Ein frischer Start lädt jedes Mal dieselben Module, das ist der größte Teil seiner Rechenzeit, und
fast jeder Test der Abnahme startet eine App. Der Vorrat (`forkserver`) führt selbst nichts aus:
Jede App beginnt bei `main` wie von der Kommandozeile, mit eigenem Speicher und eigener Umgebung.
"""

import multiprocessing
import os
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import timedelta
from functools import partial
from multiprocessing.process import BaseProcess
from pathlib import Path
from typing import Any

# Unter Windows gibt es das nicht, und `pyright` prüft für dort. Die Abnahme läuft nur unter Linux.
_STORE: Any = multiprocessing.get_context("forkserver")  # pyright: ignore[reportCallIssue, reportArgumentType]
_STORE.set_forkserver_preload(["officorama.__main__", __name__])


def launch(
    arguments: Sequence[str],
    own: Mapping[str, str],
    log: Path,
    *,
    watchful: bool = False,
    begins: float = 0,
) -> BaseProcess:
    """`own` gilt nur für diese App. Was sie ausgibt, steht in `log`. `watchful`: Sie sieht bei
    jeder Runde in den Dateien von früher nach statt höchstens einmal je Minute. `begins`: Mit
    dieser Sekunde beginnt die Vorführung."""
    process: BaseProcess = _STORE.Process(
        target=_run, args=(list(arguments), {**os.environ, **own}, log, watchful, begins)
    )
    process.start()
    return process


def _run(
    arguments: list[str], environment: dict[str, str], log: Path, watchful: bool, begins: float
) -> None:
    from officorama import __main__ as program
    from officorama.team.application import following

    if watchful:
        following.SELDOM = timedelta(0)
    if begins:
        program.demo = partial(program.demo, clock=_clock_from(begins))

    file = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    os.dup2(file, 1)
    os.dup2(file, 2)
    os.close(file)
    # Der Vorrat kennt nur die Umgebung, in der er selbst begann.
    os.environ.clear()
    os.environ.update(environment)
    raise SystemExit(program.main(arguments))


def _clock_from(second: float) -> Callable[[], float]:
    """Zuerst fragt die Vorführung, wann sie beginnt."""
    began = time.monotonic()
    first = iter((began - second,))
    return lambda: next(first, time.monotonic())
