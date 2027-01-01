"""Das Kassenbuch in SQLite: `verbrauch.db` unter `%LOCALAPPDATA%\\Officorama` (docs/adr/0019).

Alles darin steht auch in den Protokollen, außer den Ständen des Limits und den Zweifeln. Ändert
sich der Aufbau, die Preisliste oder die geprüfte Version von Claude Code, fängt das Buch deshalb
leer an und wird neu gelesen; Stände und Zweifel bleiben.
"""

import sqlite3
import zlib
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from officorama.shared.database import Database
from officorama.shared.language import sentence
from officorama.sitzungen.domain.fit import TESTED, Doubt
from officorama.sitzungen.domain.tokens import Tokens, price_list
from officorama.verbrauch.domain.booking import Amount, Booking, First, LedgerError, Sums, Use, Used
from officorama.verbrauch.domain.limit import KEPT_POINTS, Point, Window
from officorama.verbrauch.ports.ledger import Ledger, LimitDiary, Mark, Opened, Page

NAME = "verbrauch.db"
_SCHEMA = """
DROP TABLE IF EXISTS office;
DROP TABLE IF EXISTS transcript;
DROP TABLE IF EXISTS answer;
DROP TABLE IF EXISTS first;
DROP TABLE IF EXISTS use;
CREATE TABLE office (id TEXT PRIMARY KEY, since REAL NOT NULL) WITHOUT ROWID;
CREATE TABLE transcript (
    id TEXT PRIMARY KEY, office TEXT NOT NULL, bookmark TEXT NOT NULL, rereads INTEGER NOT NULL,
    copy INTEGER NOT NULL, opens INTEGER NOT NULL, written REAL NOT NULL
) WITHOUT ROWID;
CREATE TABLE answer (
    id TEXT PRIMARY KEY, office TEXT NOT NULL, session TEXT NOT NULL, copy INTEGER NOT NULL,
    at REAL NOT NULL, model TEXT NOT NULL, input INTEGER NOT NULL,
    cache_write_5m INTEGER NOT NULL, cache_write_1h INTEGER NOT NULL,
    cache_read INTEGER NOT NULL, output INTEGER NOT NULL, rereads INTEGER NOT NULL,
    weighted REAL NOT NULL, reread REAL NOT NULL
) WITHOUT ROWID;
CREATE INDEX answer_of_office ON answer (office, at);
CREATE TABLE first (session TEXT PRIMARY KEY, answer TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE use (
    id TEXT PRIMARY KEY, office TEXT NOT NULL, session TEXT NOT NULL, at REAL NOT NULL,
    tool TEXT NOT NULL, which TEXT NOT NULL
) WITHOUT ROWID;
CREATE INDEX use_of_office ON use (office);
CREATE TABLE IF NOT EXISTS level (
    span TEXT NOT NULL, at REAL NOT NULL, percent REAL NOT NULL, resets_at REAL NOT NULL,
    PRIMARY KEY (span, at)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS doubt (
    session TEXT PRIMARY KEY, office TEXT NOT NULL, last REAL NOT NULL, tested TEXT NOT NULL
) WITHOUT ROWID;
"""
_VERSION = 1 + zlib.crc32((_SCHEMA + price_list() + TESTED).encode()) % (2**31 - 1)
"""Ein Fingerabdruck statt einer Nummer: So vergisst niemand, sie hochzuzählen."""


class LedgerFile(Ledger, LimitDiary):
    def __init__(self, folder: Path) -> None:
        self._file = Database(folder / NAME, _prepare, LedgerError)

    def open(self, office: str, since: datetime) -> Opened:
        with self._file.writing() as file:
            wanted = since.timestamp()
            known = file.execute("SELECT since FROM office WHERE id = ?", (office,)).fetchone()
            if known is None or wanted < known[0]:
                file.execute("DELETE FROM transcript WHERE office = ?", (office,))
                file.execute("INSERT OR REPLACE INTO office VALUES (?, ?)", (office, wanted))
                return Opened(since, {})
            marks = file.execute(
                "SELECT id, bookmark, rereads, copy, opens FROM transcript WHERE office = ?",
                (office,),
            )
            return Opened(
                _moment(known[0]),
                {
                    id_: Mark(mark, bool(rereads), bool(copy), bool(opens))
                    for id_, mark, rereads, copy, opens in marks
                },
            )

    def book(self, office: str, pages: Sequence[Page]) -> None:
        with self._file.writing() as file:
            file.execute("BEGIN IMMEDIATE")
            _expect(file, office)
            for page in pages:
                for booking in page.bookings:
                    _enter(file, office, page, booking)
                _note(file, office, page.session, page.uses)
                if page.first:
                    file.execute(
                        "INSERT OR REPLACE INTO first VALUES (?, ?)", (page.session, page.first)
                    )
                mark = page.mark
                file.execute(
                    "INSERT OR REPLACE INTO transcript VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        page.transcript,
                        office,
                        mark.bookmark,
                        mark.rereads,
                        mark.copy,
                        mark.opens,
                        page.written.timestamp(),
                    ),
                )

    def sums(self, office: str, since: datetime) -> Sums:
        span = (office, since.timestamp())
        with self._file.reading() as file:
            _expect(file, office)
            sessions = _amounts(file, office, since, None)
            models = file.execute(
                "SELECT model FROM answer WHERE office = ? AND at >= ?"
                " GROUP BY model ORDER BY max(at) DESC, model",
                span,
            )
            firsts = file.execute(
                "SELECT first.session, at, input + cache_write_5m + cache_write_1h + cache_read"
                " FROM answer JOIN first ON answer = id WHERE office = ? AND at >= ?"
                " ORDER BY at DESC, first.session",
                span,
            )
            return Sums(
                sessions,
                tuple(model for (model,) in models),
                tuple(First(session, _moment(at), context) for session, at, context in firsts),
            )

    def between(self, office: str, since: datetime, until: datetime | None) -> dict[str, Amount]:
        with self._file.reading() as file:
            _expect(file, office)
            return _amounts(file, office, since, until)

    def elsewhere(self, office: str, since: datetime, until: datetime | None) -> frozenset[str]:
        with self._file.reading() as file:
            _expect(file, office)
            rows = file.execute(
                "SELECT DISTINCT session FROM answer WHERE office != ? AND at >= ? AND at < ?",
                (office, *_bounds(since, until)),
            )
            return frozenset(session for (session,) in rows)

    def used(self, office: str) -> Used | None:
        with self._file.reading() as file:
            begin = file.execute("SELECT since FROM office WHERE id = ?", (office,)).fetchone()
            if begin is None:
                return None
            rows = file.execute(
                "SELECT session, tool, which, count(*) FROM use WHERE office = ?"
                " GROUP BY session, tool, which",
                (office,),
            )
            sessions = defaultdict[str, dict[tuple[str, str], int]](dict)
            for session, tool, which, count in rows:
                sessions[session][tool, which] = count
            return Used(_moment(begin[0]), dict(sessions))

    def forget(self, before: datetime) -> None:
        limit = (before.timestamp(),)
        with self._file.writing() as file:
            file.execute("DELETE FROM answer WHERE at < ?", limit)
            file.execute("DELETE FROM first WHERE answer NOT IN (SELECT id FROM answer)")
            file.execute("DELETE FROM use WHERE at < ?", limit)
            file.execute("DELETE FROM transcript WHERE written < ?", limit)
            file.execute("DELETE FROM doubt WHERE last < ?", limit)

    def doubt(self, doubts: Mapping[str, Doubt]) -> None:
        """Bei diesen Sitzungen fehlten Tokens. Je Sitzung gilt das jüngste."""
        rows = [(key, each.office, each.last.timestamp(), TESTED) for key, each in doubts.items()]
        with self._file.writing() as file:
            file.executemany(
                "INSERT INTO doubt VALUES (?, ?, ?, ?) ON CONFLICT (session) DO UPDATE SET"
                " office = excluded.office, last = excluded.last, tested = excluded.tested"
                " WHERE excluded.last >= last OR excluded.tested <> tested",
                rows,
            )

    def doubts(self) -> Mapping[str, Doubt]:
        """Wer `TESTED` anhebt, hat auch das Lesen angepasst, und das Buch liest alles neu."""
        with self._file.reading() as file:
            rows = file.execute(
                "SELECT session, office, last FROM doubt WHERE tested = ?", (TESTED,)
            )
            return {session: Doubt(office, _moment(last)) for session, office, last in rows}

    def points(self, window: Window) -> Sequence[Point]:
        with self._file.reading() as file:
            rows = file.execute(
                "SELECT at, percent, resets_at FROM level WHERE span = ? ORDER BY at",
                (window.value,),
            )
            return [Point(_moment(at), percent, _moment(resets)) for at, percent, resets in rows]

    def add(self, window: Window, point: Point) -> None:
        with self._file.writing() as file:
            file.execute(
                "INSERT OR REPLACE INTO level VALUES (?, ?, ?, ?)",
                (window.value, point.at.timestamp(), point.percent, point.resets_at.timestamp()),
            )
            file.execute("DELETE FROM level WHERE at < ?", ((point.at - KEPT_POINTS).timestamp(),))


def _prepare(file: sqlite3.Connection) -> None:
    if _version(file) == _VERSION:
        return
    file.execute("BEGIN IMMEDIATE")
    # Vielleicht war ein anderer Thread schneller. Noch einmal leeren hieße, seine Buchungen zu
    # verlieren.
    if _version(file) != _VERSION:
        for statement in _SCHEMA.split(";"):
            file.execute(statement)
        file.execute(f"PRAGMA user_version = {_VERSION}")
    file.commit()


def _version(file: sqlite3.Connection) -> int:
    [(version,)] = file.execute("PRAGMA user_version")
    return version


def _expect(file: sqlite3.Connection, office: str) -> None:
    """War die Datei beschädigt, legt sie auch die Quelle „Limit“ beiseite. In der neuen fehlt, was
    der Aufrufer für gebucht hält."""
    if not file.execute("SELECT 1 FROM office WHERE id = ?", (office,)).fetchone():
        raise LedgerError(sentence("file.starts_over", file=NAME))


def _amounts(
    file: sqlite3.Connection, office: str, since: datetime, until: datetime | None
) -> dict[str, Amount]:
    rows = file.execute(
        "SELECT session, count(*), total(weighted), total(reread), sum(input),"
        " sum(cache_write_5m), sum(cache_write_1h), sum(cache_read), sum(output)"
        " FROM answer WHERE office = ? AND at >= ? AND at < ? GROUP BY session",
        (office, *_bounds(since, until)),
    )
    return {
        session: Amount(answers, weighted, reread, Tokens(*tokens))
        for session, answers, weighted, reread, *tokens in rows
    }


def _bounds(since: datetime, until: datetime | None) -> tuple[float, float]:
    return since.timestamp(), until.timestamp() if until else float("inf")


def _note(file: sqlite3.Connection, office: str, session: str, uses: Sequence[Use]) -> None:
    """Ein Aufruf zählt einmal, auch wenn er in einer Abzweigung noch einmal steht. Dieselbe Sitzung
    gehört dem Büro, das sie jetzt liest, wie in `_enter`."""
    file.executemany(
        "INSERT INTO use VALUES (?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (id) DO UPDATE SET office = excluded.office"
        " WHERE session = excluded.session",
        [(use.call, office, session, use.at.timestamp(), use.tool, use.which) for use in uses],
    )


def _enter(file: sqlite3.Connection, office: str, page: Page, booking: Booking) -> None:
    session, copy = page.session, page.mark.copy
    known = file.execute(
        "SELECT office, session, copy, at, model, input, cache_write_5m, cache_write_1h,"
        " cache_read, output, rereads FROM answer WHERE id = ?",
        (booking.answer,),
    ).fetchone()
    if known:
        owner, first, from_copy, at, model, *tokens, rereads = known
        # Dieselbe Sitzung gehört dem Büro, das sie jetzt liest: Aus ihrem Unterordner kann ein
        # eigenes geworden sein. Von zweien gilt das Original, auch wenn die Kopie zuerst kam.
        if session != first and (copy or not from_copy):
            office, session, copy = owner, first, from_copy
        earlier = Booking(booking.answer, _moment(at), model, Tokens(*tokens), bool(rereads))
        booking = earlier.merged(booking)
    tokens = booking.tokens
    file.execute(
        "INSERT OR REPLACE INTO answer VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            booking.answer,
            office,
            session,
            copy,
            booking.at.timestamp(),
            booking.model,
            tokens.input,
            tokens.cache_write_5m,
            tokens.cache_write_1h,
            tokens.cache_read,
            tokens.output,
            booking.rereads,
            booking.weighted,
            booking.reread,
        ),
    )


def _moment(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC).astimezone()
