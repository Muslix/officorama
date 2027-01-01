"""`schlange.db` im eigenen Ordner: wer einen Platz hat und wer wartet.

Jeder Zugriff sperrt sie von Anfang an: Sonst läsen zwei zugleich, dass ein Platz frei ist. Geht sie
verloren, fragen alle neu, und gezählt wird weiter, was läuft.
"""

import sqlite3
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import astuple, fields
from datetime import UTC, datetime
from pathlib import Path

from officorama.plaetze.domain.line import Request, Stand
from officorama.plaetze.ports.line_store import LineError, LineStore, Sheet
from officorama.shared.database import Database

NAME = "schlange.db"
_COLUMNS = tuple(each.name for each in fields(Request))
_ALL = f"SELECT {', '.join(_COLUMNS)} FROM request ORDER BY asked, id"  # noqa: S608 (feste Namen)
_PUT = f"INSERT OR REPLACE INTO request VALUES ({', '.join('?' * len(_COLUMNS))})"  # noqa: S608
_MOMENTS = ("asked", "alive", "granted")
_FLAGS = ("leaves", "told")


def _prepare(file: sqlite3.Connection) -> None:
    # Ohne auf die Platte zu warten: Nach einem Stromausfall läuft ohnehin nichts davon mehr.
    file.execute("PRAGMA synchronous = OFF")
    file.execute("BEGIN IMMEDIATE")
    file.execute(f"CREATE TABLE IF NOT EXISTS request ({', '.join(_COLUMNS)}, PRIMARY KEY (id))")
    file.execute("CREATE TABLE IF NOT EXISTS office (looked)")


class LineFile(LineStore):
    def __init__(self, folder: Path) -> None:
        self._path = folder / NAME
        self._database = Database(self._path, _prepare, LineError)

    @contextmanager
    def changing(self) -> Generator[Sheet]:
        with self._database.writing() as file:
            yield _Sheet(file)

    def mark(self) -> object:
        try:
            found = self._path.stat()
        except OSError:
            return None
        return found.st_mtime_ns, found.st_size


class _Sheet(Sheet):
    def __init__(self, file: sqlite3.Connection) -> None:
        self._file = file

    def requests(self) -> tuple[Request, ...]:
        rows = self._file.execute(_ALL)
        return tuple(map(_request, rows))

    def find(self, request: str) -> Request | None:
        return next((each for each in self.requests() if each.id == request), None)

    def put(self, request: Request) -> None:
        values = [
            each.timestamp() if isinstance(each, datetime) else each for each in astuple(request)
        ]
        self._file.execute(_PUT, values)

    def drop(self, requests: Iterable[str]) -> None:
        self._file.executemany("DELETE FROM request WHERE id = ?", [(each,) for each in requests])

    def looked(self) -> datetime | None:
        row = self._file.execute("SELECT max(looked) FROM office").fetchone()
        return None if row[0] is None else _moment(row[0])

    def look(self, at: datetime) -> None:
        self._file.execute("DELETE FROM office")
        self._file.execute("INSERT INTO office VALUES (?)", (at.timestamp(),))


def _request(row: tuple[object, ...]) -> Request:
    values = dict(zip(_COLUMNS, row, strict=True))
    for name in _MOMENTS:
        values[name] = None if values[name] is None else _moment(values[name])
    for name in _FLAGS:
        values[name] = bool(values[name])
    values["stand"] = Stand(str(values["stand"]))
    return Request(**values)  # pyright: ignore[reportArgumentType]


def _moment(seconds: object) -> datetime:
    return datetime.fromtimestamp(float(str(seconds)), UTC).astimezone()
