"""Ruft Git auf: nur lesend, ohne eine Sperre im Repo zu halten und nie länger als erlaubt."""

import contextlib
import subprocess
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryFile
from types import MappingProxyType
from typing import IO

import psutil

from officorama.shared.git_command import (
    NO_WINDOW,
    GitError,
    complained,
    git_command,
    git_surroundings,
)
from officorama.shared.language import sentence


def run_git(
    folder: Path,
    *arguments: str,
    patience: float,
    given: bytes = b"",
    nothing: int = 0,
    places: Mapping[str, str] = MappingProxyType({}),
) -> bytes:
    """`nothing` ist der Rückgabewert, mit dem Git sagt, dass es nichts gefunden hat. `places` sagt
    ihm mit Umgebungsvariablen, wo das Repo liegt und wohin es schreibt."""
    with TemporaryFile() as answer:
        _run(folder, arguments, patience, given, nothing, places, answer)
        answer.seek(0)
        return answer.read()


def write_git(folder: Path, *arguments: str, patience: float, target: IO[bytes]) -> None:
    """Wie `run_git`, aber die Antwort geht gleich in diese Datei: Ein Film passt nicht in den
    Speicher."""
    _run(folder, arguments, patience, b"", 0, {}, target)


def _run(
    folder: Path,
    arguments: tuple[str, ...],
    patience: float,
    given: bytes,
    nothing: int,
    places: Mapping[str, str],
    answer: IO[bytes],
) -> None:
    # Dateien statt Pipes: Eine Pipe bliebe nach der Zeit offen, solange ein Kind von Git lebt.
    with TemporaryFile() as question, TemporaryFile() as complaint:
        question.write(given)
        question.seek(0)
        try:
            process = subprocess.Popen(  # noqa: S603 (feste Befehle, keine Shell)
                git_command(folder, arguments),
                stdin=question,
                stdout=answer,
                stderr=complaint,
                creationflags=NO_WINDOW,
                env={**git_surroundings(), **places},
            )
        except OSError:
            raise GitError(sentence("git.missing")) from None
        try:
            code = process.wait(patience)
        except subprocess.TimeoutExpired:
            stop(process)
            raise GitError(sentence("git.slow", seconds=round(patience))) from None
        complaint.seek(0)
        if code not in (0, nothing):
            raise complained(complaint.read().decode("utf-8", errors="replace").strip())


def stop(process: subprocess.Popen[bytes]) -> None:
    """Samt Kindern: Unter Windows startet `git.exe` oft nur das eigentliche Git."""
    with contextlib.suppress(psutil.Error):
        for child in psutil.Process(process.pid).children(recursive=True):
            child.kill()
    process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(1)
