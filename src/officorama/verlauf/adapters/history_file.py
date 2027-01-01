"""Der Verlauf in SQLite: `verlauf.db` unter `%LOCALAPPDATA%\\Officorama` (docs/adr/0011).

Das Büro schreibt etwa einmal je Minute, `officorama pruefen` liest daneben.
"""

import sqlite3
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath

from officorama.shared.database import Database
from officorama.shared.texts import mended
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import (
    MACHINE,
    WHOLE,
    Chapter,
    Footprint,
    HistoryError,
    Mark,
    MarkKind,
    Said,
    Stretch,
)
from officorama.verlauf.ports.sources import Chronicle, ProgramTime, Watched
from officorama.verlauf.ports.storage import Diary, Round, RoundArchive, Shelf

NAME = "verlauf.db"
_SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS person (id TEXT PRIMARY KEY, project TEXT NOT NULL, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS condition (
    person TEXT NOT NULL, begin REAL NOT NULL, end REAL NOT NULL, condition TEXT NOT NULL,
    PRIMARY KEY (person, begin)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS load (
    minute REAL NOT NULL, subject TEXT NOT NULL, program TEXT NOT NULL, seconds REAL NOT NULL,
    cpu REAL NOT NULL, ram_mb REAL NOT NULL, gpu REAL NOT NULL, vram_mb REAL NOT NULL,
    PRIMARY KEY (minute, subject, program)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS message (
    at REAL NOT NULL, project TEXT NOT NULL, sender TEXT NOT NULL, recipient TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS message_at ON message (at);
CREATE TABLE IF NOT EXISTS round (
    project TEXT NOT NULL, number INTEGER NOT NULL, begin REAL NOT NULL, end REAL NOT NULL,
    numbers TEXT, PRIMARY KEY (project, number)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mark (
    project TEXT NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL, at REAL NOT NULL, person TEXT,
    text TEXT NOT NULL, PRIMARY KEY (project, kind, key)
) WITHOUT ROWID;
PRAGMA user_version = 2;
COMMIT;
"""
"""Auch für ältere Dateien: Was es schon gibt, bleibt. Mit Version 2 kamen die Marken dazu."""
LAYOUT = 2
_REMEMBERED_FOR_GOOD = (MarkKind.DONE.value, MarkKind.QUESTION.value)
_ADD_MARK = """
INSERT INTO mark VALUES (:project, :kind, :key, :at, :person, :text)
ON CONFLICT (project, kind, key) DO UPDATE SET
    at = CASE WHEN :again THEN excluded.at ELSE at END,
    person = CASE WHEN :again THEN excluded.person ELSE coalesce(person, excluded.person) END,
    text = excluded.text
"""
"""Dieselbe Regel wie `Mark.seen_again`, denn nach einem Neustart weiß nur die Datei, was galt."""
_ADD_LOAD = """
INSERT INTO load VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (minute, subject, program) DO UPDATE SET
    cpu = (cpu * seconds + excluded.cpu * excluded.seconds) / (seconds + excluded.seconds),
    ram_mb = (ram_mb * seconds + excluded.ram_mb * excluded.seconds) / (seconds + excluded.seconds),
    gpu = (gpu * seconds + excluded.gpu * excluded.seconds) / (seconds + excluded.seconds),
    vram_mb = (vram_mb * seconds + excluded.vram_mb * excluded.seconds)
        / (seconds + excluded.seconds),
    seconds = seconds + excluded.seconds
"""
"""Nach einem Neustart in derselben Minute kommt der Rest dazu."""


class HistoryFile(Diary, RoundArchive, Chronicle, Shelf):
    def __init__(self, folder: Path) -> None:
        self._file = Database(folder / NAME, _prepare, HistoryError)

    def save(self, chapter: Chapter, messages: Sequence[Said], marks: Sequence[Mark]) -> None:
        with self._file.writing() as file:
            file.executemany(
                "INSERT INTO person VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE"
                " SET project = excluded.project, name = excluded.name",
                [(each.person, _key(each.project), mended(each.name)) for each in chapter.people],
            )
            file.executemany(
                "INSERT INTO condition VALUES (?, ?, ?, ?) ON CONFLICT (person, begin) DO UPDATE"
                " SET end = excluded.end",
                [
                    (each.person, each.begin.timestamp(), each.end.timestamp(), each.condition)
                    for each in chapter.stretches
                ],
            )
            file.executemany(
                _ADD_LOAD,
                [
                    (
                        each.minute.timestamp(),
                        each.subject,
                        each.program,
                        each.seconds,
                        each.load.cpu,
                        each.load.ram_mb,
                        each.load.gpu,
                        each.load.vram_mb,
                    )
                    for each in chapter.loads
                ],
            )
            file.executemany(
                "INSERT INTO message VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        each.at.timestamp(),
                        _key(each.project),
                        each.sender,
                        each.recipient,
                        mended(each.text),
                    )
                    for each in messages
                ],
            )
            file.executemany(
                _ADD_MARK,
                [
                    {
                        "project": _key(each.project),
                        "kind": each.kind.value,
                        "key": mended(each.key),
                        "at": each.at.timestamp(),
                        "person": each.person,
                        "text": mended(each.text),
                        "again": each.again,
                    }
                    for each in marks
                ],
            )

    def forget(self, before: datetime) -> None:
        limit = (before.timestamp(),)
        with self._file.writing() as file:
            file.execute("DELETE FROM condition WHERE end < ?", limit)
            file.execute("DELETE FROM load WHERE minute < ?", limit)
            file.execute("DELETE FROM message WHERE at < ?", limit)
            file.execute(
                "DELETE FROM mark WHERE at < ? AND kind NOT IN (?, ?)",
                (*limit, *_REMEMBERED_FOR_GOOD),
            )
            file.execute("DELETE FROM person WHERE id NOT IN (SELECT person FROM condition)")

    def rounds(self, project: str) -> Sequence[Round]:
        with self._file.reading() as file:
            found = file.execute(
                "SELECT number, begin, end, numbers FROM round WHERE project = ? ORDER BY number",
                (_key(project),),
            )
            return [
                Round(project, number, _moment(begin), _moment(end), numbers)
                for number, begin, end, numbers in found
            ]

    def keep(self, round_: Round) -> None:
        with self._file.writing() as file:
            file.execute(
                "INSERT INTO round VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (
                    _key(round_.project),
                    round_.number,
                    round_.begin.timestamp(),
                    round_.end.timestamp(),
                    round_.numbers,
                ),
            )

    def watched(self, project: str, period: Period) -> Watched:
        """Gilt auf die Minute genau: Eine Minute zählt dort, wo sie beginnt."""
        span = (period.begin.timestamp(), period.end.timestamp())
        with self._file.reading() as file:
            [(seconds,)] = file.execute(
                "SELECT total(seconds) FROM load WHERE minute >= ? AND minute < ?"
                " AND subject = ? AND program = ?",
                (*span, MACHINE, WHOLE),
            )
            programs = file.execute(
                "SELECT person.name, program, sum(seconds) FROM load"
                " JOIN person ON person.id = subject"
                " WHERE minute >= ? AND minute < ? AND project = ? AND program != ?"
                " GROUP BY person.name, program ORDER BY person.name, program",
                (*span, _key(project), WHOLE),
            )
            return Watched(seconds, tuple(ProgramTime(*row) for row in programs))

    def names(self) -> Mapping[str, str]:
        with self._file.reading() as file:
            return dict(file.execute("SELECT id, name FROM person").fetchall())

    def first(self) -> datetime | None:
        with self._file.reading() as file:
            [(first,)] = file.execute(
                "SELECT min(at) FROM (SELECT min(begin) AS at FROM condition"
                " UNION ALL SELECT min(minute) FROM load UNION ALL SELECT min(at) FROM message)"
            )
            return None if first is None else _moment(first)

    def measured(self, period: Period) -> Sequence[datetime]:
        with self._file.reading() as file:
            found = file.execute(
                "SELECT minute FROM load WHERE minute >= ? AND minute < ? AND subject = ?"
                " AND program = ? ORDER BY minute",
                (*_span(period), MACHINE, WHOLE),
            )
            return [_moment(minute) for (minute,) in found]

    def stretches(self, period: Period, project: str | None = None) -> Sequence[Stretch]:
        begin, end = _span(period)
        with self._file.reading() as file:
            found = file.execute(
                "SELECT person, condition, begin, end FROM condition"
                " JOIN person ON person.id = person"
                " WHERE end > ? AND begin < ? AND (? IS NULL OR project = ?) ORDER BY begin",
                (begin, end, *(2 * (None if project is None else _key(project),))),
            )
            return [
                Stretch(person, condition, _moment(since), _moment(until))
                for person, condition, since, until in found
            ]

    def said(self, project: str, period: Period) -> Sequence[Said]:
        with self._file.reading() as file:
            found = file.execute(
                "SELECT at, sender, recipient, text FROM message"
                " WHERE at >= ? AND at < ? AND project = ? ORDER BY at",
                (*_span(period), _key(project)),
            )
            return [Said(_moment(at), project, *rest) for at, *rest in found]

    def footprints(self, project: str, period: Period) -> Sequence[Footprint]:
        with self._file.reading() as file:
            found = file.execute(
                "SELECT subject, sum(seconds), sum(ram_mb * seconds) / sum(seconds) FROM load"
                " JOIN person ON person.id = subject"
                " WHERE minute >= ? AND minute < ? AND project = ? AND program = ?"
                " GROUP BY subject HAVING sum(seconds) > 0",
                (*_span(period), _key(project), WHOLE),
            )
            return [Footprint(*row) for row in found]

    def marks(self, project: str, period: Period) -> Sequence[Mark]:
        with self._file.reading() as file:
            found = file.execute(
                "SELECT at, kind, key, person, text FROM mark"
                " WHERE at >= ? AND at < ? AND project = ? ORDER BY at",
                (*_span(period), _key(project)),
            )
            return [
                Mark(_moment(at), project, MarkKind(kind), key, person, text)
                for at, kind, key, person, text in found
            ]


def _prepare(file: sqlite3.Connection) -> None:
    [(version,)] = file.execute("PRAGMA user_version")
    if version < LAYOUT:
        file.executescript(_SCHEMA)


def _span(period: Period) -> tuple[float, float]:
    return period.begin.timestamp(), period.end.timestamp()


def _key(project: str) -> str:
    """`e:\\Spiel` und `E:/Spiel/` sind derselbe Ordner."""
    return str(PureWindowsPath(project)).casefold()


def _moment(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC).astimezone()
