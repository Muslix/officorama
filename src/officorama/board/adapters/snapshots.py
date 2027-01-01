"""`board.db` als Ganzes: ein geprüftes Abbild im Speicher, von dort als eine Datei auf die Platte.

Der Umweg über den Speicher lohnt sich: Im Zielordner öffnet niemand eine Datenbank, dort entsteht
also nichts daneben, und ein Netzlaufwerk ohne Sperren reicht (docs/adr/0034-sicherung.md).
"""

import contextlib
import errno
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from officorama.board.domain.backups import Backup
from officorama.board.domain.refusals import BoardError, DamagedError
from officorama.shared.language import sentence

FOLDER = "sicherungen"

_DAMAGED = (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT)
_LOCKED = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
_FULL = (errno.ENOSPC, errno.EDQUOT)
_ROLLBACK = b"\1\1"
"""An den Stellen 18 und 19: ohne WAL. Mit WAL lässt sich ein Abbild nicht aus dem Speicher öffnen
(https://sqlite.org/c3ref/deserialize.html)."""


def file_of(backup: Backup) -> str:
    return f"board-{backup.name}.db"


def own_folder(home: Path) -> Path:
    """Der voreingestellte Ordner, neben `board.db`."""
    folder = home / FOLDER
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise _unwritten(error, folder) from error
    return folder


def explained(error: sqlite3.Error, file: str) -> BoardError:
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF  # Dahinter stehen nur Einzelheiten.
    if code in _DAMAGED:
        return DamagedError(sentence("cards.file_damaged", file=file))
    if code in _LOCKED:
        return BoardError(sentence("cards.file_locked", file=file))
    return BoardError(sentence("cards.file_unusable", file=file, problem=str(error)))


def snapshot(path: Path, patience: float) -> bytes:
    """Der Stand von jetzt. Wer gerade schreibt, wartet nicht, und was er noch nicht abgeschlossen
    hat, fehlt darin."""
    try:
        with (
            closing(sqlite3.connect(path, timeout=patience, autocommit=True)) as file,
            closing(sqlite3.connect(":memory:")) as copy,
        ):
            # Erst lesen: Ist die Datei gesperrt, wartet das nur `patience` lang, `backup` ewig.
            file.execute("BEGIN")
            file.execute("SELECT count(*) FROM sqlite_schema").fetchone()
            file.backup(copy)
            _check(copy, path.name)
            data = copy.serialize()
    except sqlite3.Error as error:
        raise explained(error, path.name) from error
    return data[:18] + _ROLLBACK + data[20:]


def opened(data: bytes) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", autocommit=True)
    connection.deserialize(data)
    return connection


def read(path: Path) -> bytes:
    """Eine Sicherung, geprüft."""
    try:
        data = path.read_bytes()
        with closing(opened(data)) as file:
            _check(file, path.name)
    except OSError as error:
        problem = error.strerror or type(error).__name__
        raise BoardError(sentence("backup.unreadable", problem=problem)) from error
    except sqlite3.Error as error:
        raise explained(error, path.name) from error
    return data


def write(path: Path, data: bytes) -> None:
    """Ganz oder gar nicht, und erst, wenn sie sich wieder öffnen lässt."""
    draft = path.with_name(f"{path.name}.neu")
    try:
        with draft.open("wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        read(draft)
        os.replace(draft, path)
    except OSError as error:
        raise _unwritten(error, path.parent) from error
    finally:
        with contextlib.suppress(OSError):
            draft.unlink()  # Ist alles gut, gibt es ihn nicht mehr.


def _unwritten(error: OSError, folder: Path) -> BoardError:
    if error.errno in _FULL:
        return BoardError(sentence("backup.full", folder=str(folder)))
    problem = error.strerror or type(error).__name__
    return BoardError(sentence("backup.unwritable", folder=str(folder), problem=problem))


def _check(file: sqlite3.Connection, name: str) -> None:
    [verdict] = file.execute("PRAGMA integrity_check(1)").fetchone()
    if verdict != "ok":
        raise DamagedError(sentence("cards.file_damaged", file=name))
