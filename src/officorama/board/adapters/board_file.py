"""Die Boards aller Büros in SQLite: `board.db` unter `%LOCALAPPDATA%\\Officorama`.

Anders als `shared/database.py`: Hier schreiben mehrere Programme zugleich, und was darin steht,
gibt es nirgends sonst. Eine beschädigte oder neuere Datei bleibt deshalb liegen, wie sie ist
(docs/adr/0026-board.md).
"""

import json
import sqlite3
import time
from collections.abc import Collection, Generator, Iterable, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from datetime import time as wall_time
from functools import lru_cache
from pathlib import Path
from typing import Any

from officorama.board.adapters.snapshots import (
    explained,
    file_of,
    opened,
    own_folder,
    snapshot,
    write,
)
from officorama.board.domain.actors import Actor, Meant, for_someone
from officorama.board.domain.backups import Backup, Occasion
from officorama.board.domain.card import (
    Card,
    Column,
    Contents,
    Effort,
    OnlyIf,
    Priority,
    Question,
    Texts,
    Verdict,
)
from officorama.board.domain.commission import Commission
from officorama.board.domain.delivery import Delivery, Stand
from officorama.board.domain.evidence import Doubt, Evidence, Lack, Made
from officorama.board.domain.guidelines import Guideline, Heard, Pace
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.history import ALSO_LAID_ASIDE, OFFICE, Entry, What
from officorama.board.domain.insight import Insight, Kind
from officorama.board.domain.measuring import Figures, Measure
from officorama.board.domain.meetings import Look, Meeting, Said, Stage
from officorama.board.domain.observations import Closing, Observation, Reached, Voice, Way
from officorama.board.domain.recurring import Every, Recurring, Schedule, Wanted
from officorama.board.domain.reforms import Better, Filed, Hint, LeftOut, OwnCase, Reform
from officorama.board.domain.reforms import Verdict as Found
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.roster import BoardRole, Roster
from officorama.board.domain.rule import Decided, Rule, Standing
from officorama.board.ports.store import Sheet, Store
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.shared.language import sentence
from officorama.shared.roles import is_examiner

NAME = "board.db"
PATIENCE = 5.0
"""So viele Sekunden wartet jeder, bis ein anderer fertig geschrieben hat."""

STEPS = (
    """
CREATE TABLE card (
    office TEXT NOT NULL, number INTEGER NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL,
    done_when TEXT NOT NULL, files TEXT NOT NULL, needs TEXT NOT NULL, version INTEGER NOT NULL,
    stage TEXT NOT NULL, place INTEGER NOT NULL, priority TEXT NOT NULL, meant_for TEXT,
    holder TEXT, builders TEXT NOT NULL, reopened INTEGER NOT NULL, hidden INTEGER NOT NULL,
    PRIMARY KEY (office, number)
);
CREATE TABLE question (
    office TEXT NOT NULL, number INTEGER NOT NULL, text TEXT NOT NULL, background TEXT NOT NULL,
    answers TEXT NOT NULL, recommendation TEXT NOT NULL, asked_by TEXT NOT NULL,
    asked_at REAL NOT NULL, card INTEGER, answer TEXT, answered_at REAL, version INTEGER NOT NULL,
    hidden INTEGER NOT NULL, PRIMARY KEY (office, number)
);
CREATE TABLE entry (
    id INTEGER PRIMARY KEY, office TEXT NOT NULL, number INTEGER NOT NULL, at REAL NOT NULL,
    who TEXT NOT NULL, what TEXT NOT NULL, text TEXT NOT NULL, before TEXT NOT NULL
);
CREATE INDEX entry_of ON entry (office, number);
""",
    """
ALTER TABLE card ADD COLUMN known_as TEXT NOT NULL DEFAULT '';
ALTER TABLE question ADD COLUMN known_as TEXT NOT NULL DEFAULT '';
""",
    """
ALTER TABLE card ADD COLUMN benefit TEXT NOT NULL DEFAULT '';
ALTER TABLE card ADD COLUMN effort TEXT;
ALTER TABLE card ADD COLUMN first_step TEXT NOT NULL DEFAULT '';
ALTER TABLE card ADD COLUMN verdict TEXT;
""",
    """
CREATE TABLE insight (
    office TEXT NOT NULL, number INTEGER NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL,
    text TEXT NOT NULL, who TEXT NOT NULL, at REAL NOT NULL, read REAL NOT NULL,
    reason TEXT NOT NULL, proof TEXT NOT NULL, roles TEXT NOT NULL, question INTEGER,
    outdated INTEGER NOT NULL, replaced_by INTEGER, origin TEXT NOT NULL, hidden INTEGER NOT NULL,
    PRIMARY KEY (office, number)
);
""",
    """
CREATE TABLE reform (
    office TEXT NOT NULL, number INTEGER NOT NULL, change TEXT NOT NULL, who TEXT NOT NULL,
    since REAL, measure TEXT, own TEXT NOT NULL, per TEXT NOT NULL, enough INTEGER NOT NULL,
    better TEXT NOT NULL, occasions TEXT NOT NULL, left_out TEXT NOT NULL, hints TEXT NOT NULL,
    filed TEXT, PRIMARY KEY (office, number)
);
CREATE TABLE figures (
    office TEXT NOT NULL, number INTEGER NOT NULL, done REAL NOT NULL, held REAL,
    messages INTEGER, spent INTEGER, read INTEGER, PRIMARY KEY (office, number)
);
""",
    """
CREATE TABLE observation (
    office TEXT NOT NULL, number INTEGER NOT NULL, way TEXT NOT NULL, text TEXT NOT NULL,
    who TEXT NOT NULL, at REAL NOT NULL, proof TEXT NOT NULL, roles TEXT NOT NULL,
    voices TEXT NOT NULL, reached TEXT NOT NULL, insight INTEGER, closed TEXT,
    PRIMARY KEY (office, number)
);
ALTER TABLE insight ADD COLUMN proposed INTEGER NOT NULL DEFAULT 0;
""",
    # Was die Leitung zurückstellte, galt bisher als neue Idee, und sie kam nicht mehr daran.
    """
UPDATE card SET verdict = 'zurueckgestellt'
WHERE stage = 'ideen' AND verdict IS NULL AND (
    SELECT what = 'zurueckgestellt' AND json_extract(who, '$[0]') <> 'du' FROM entry
    WHERE entry.office = card.office AND entry.number = card.number AND what IN (
        'angelegt', 'eingeplant', 'zurueckgestellt', 'spaeter', 'abgelehnt', 'zurueckgenommen',
        'zurueckgegeben', 'wieder_offen', 'umgezogen', 'wiederhergestellt'
    ) ORDER BY id DESC LIMIT 1
);
""",  # kein Text: So stehen die Werte in der Datei.
    """
ALTER TABLE question ADD COLUMN files TEXT NOT NULL DEFAULT '[]';
ALTER TABLE entry ADD COLUMN files TEXT NOT NULL DEFAULT '[]';
""",
    """
ALTER TABLE question ADD COLUMN meant_for TEXT NOT NULL DEFAULT '';
ALTER TABLE question ADD COLUMN delivery TEXT;
""",
    """
CREATE TABLE role (
    office TEXT NOT NULL, place INTEGER NOT NULL, name TEXT NOT NULL, does TEXT NOT NULL,
    earlier TEXT NOT NULL, PRIMARY KEY (office, place)
);
""",
    """
ALTER TABLE reform ADD COLUMN rule TEXT;
ALTER TABLE observation ADD COLUMN reform INTEGER;
CREATE TABLE meeting (
    office TEXT NOT NULL, number INTEGER NOT NULL, begun REAL NOT NULL, stage TEXT NOT NULL,
    ended REAL, moderator TEXT, looks TEXT NOT NULL, verdict TEXT NOT NULL,
    summary TEXT NOT NULL, conflicts TEXT NOT NULL, said TEXT NOT NULL, reform INTEGER,
    PRIMARY KEY (office, number)
);
""",
    """
ALTER TABLE card ADD COLUMN handed_in TEXT;
""",
    """
CREATE TABLE guideline (
    office TEXT NOT NULL, number INTEGER NOT NULL, key TEXT NOT NULL, text TEXT NOT NULL,
    who TEXT NOT NULL, since REAL NOT NULL, roles TEXT NOT NULL, place INTEGER NOT NULL,
    standing TEXT NOT NULL, version INTEGER NOT NULL, edition INTEGER NOT NULL, decided TEXT,
    PRIMARY KEY (office, number)
);
CREATE TABLE heard (
    office TEXT NOT NULL, person TEXT NOT NULL, known TEXT NOT NULL, spared TEXT NOT NULL,
    pace TEXT, PRIMARY KEY (office, person)
);
CREATE TABLE pace (office TEXT PRIMARY KEY, alone INTEGER NOT NULL, at_once INTEGER NOT NULL);
""",
    """
CREATE TABLE recurring (
    office TEXT NOT NULL, number INTEGER NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL,
    done_when TEXT NOT NULL, role TEXT NOT NULL, priority TEXT NOT NULL, every TEXT NOT NULL,
    day INTEGER NOT NULL, at TEXT NOT NULL, since REAL NOT NULL, seen TEXT NOT NULL, card INTEGER,
    paused INTEGER NOT NULL, version INTEGER NOT NULL, PRIMARY KEY (office, number)
);
""",
    """
CREATE TABLE commission (
    office TEXT NOT NULL, number INTEGER NOT NULL, text TEXT NOT NULL, at REAL NOT NULL,
    hidden INTEGER NOT NULL, split TEXT, PRIMARY KEY (office, number)
);
ALTER TABLE card ADD COLUMN commission INTEGER;
""",
    """
ALTER TABLE card ADD COLUMN only_if TEXT NOT NULL DEFAULT '[]';
""",
    """
CREATE TABLE entrusted (office TEXT PRIMARY KEY, lead_decides INTEGER NOT NULL);
""",
    """
ALTER TABLE meeting ADD COLUMN rhythm TEXT NOT NULL DEFAULT '';
ALTER TABLE meeting ADD COLUMN measured INTEGER NOT NULL DEFAULT 0;
ALTER TABLE meeting ADD COLUMN spent INTEGER;
ALTER TABLE meeting ADD COLUMN declined INTEGER NOT NULL DEFAULT 0;
""",
    """
ALTER TABLE card ADD COLUMN evidence TEXT;
""",
)
"""Der Aufbau, Schritt für Schritt. Ein Schritt, den es schon einmal gab, ändert sich nie mehr:
Neues kommt als weiterer dazu. `PRAGMA user_version` sagt, wie viele eine Datei hinter sich hat."""


class BoardFile(Store):
    def __init__(
        self, folder: Path, steps: Sequence[str] = STEPS, patience: float = PATIENCE
    ) -> None:
        self._path = folder / NAME
        self._steps = steps
        self._patience = patience

    @contextmanager
    def changing(self, office: str) -> Generator[Sheet]:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise BoardError(sentence("cards.file_no_place", file=NAME)) from error
        with self._open(self._path) as file:
            # Sofort sperren, nicht erst beim ersten Schreiben: Sonst läsen zwei zugleich, dass eine
            # Karte frei ist. Ohne COMMIT nimmt das Schließen alles zurück.
            file.execute("BEGIN IMMEDIATE")
            yield _Sheet(file, office)
            file.execute("COMMIT")

    @contextmanager
    def reading(self, office: str) -> Generator[Sheet]:
        with self._opened_to_read() as file:
            file.execute("BEGIN")
            yield _Sheet(file, office)

    def changes(self) -> Mapping[str, int]:
        with self._opened_to_read() as file:
            return dict(file.execute("SELECT office, max(id) FROM entry GROUP BY office"))

    def changes_since(self, moment: datetime) -> int:
        """Wie viele Änderungen seitdem dazukamen, in allen Büros zusammen."""
        with self._opened_to_read() as file:
            [count] = file.execute(
                "SELECT count(*) FROM entry WHERE at > ?", (moment.timestamp(),)
            ).fetchone()
            return count

    @contextmanager
    def _opened_to_read(self) -> Generator[sqlite3.Connection]:
        """Ohne Datei ist alles leer. Lesen legt keine an."""
        with self._open(self._path if self._path.is_file() else ":memory:") as file:
            yield file

    @contextmanager
    def _open(self, path: Path | str) -> Generator[sqlite3.Connection]:
        try:
            with closing(self._connect(path)) as file:
                self._prepare(file)
                yield file
        except sqlite3.Error as error:
            raise explained(error, NAME) from error

    def _connect(self, path: Path | str) -> sqlite3.Connection:
        return sqlite3.connect(path, timeout=self._patience, autocommit=True)

    def _prepare(self, file: sqlite3.Connection) -> None:
        version = self._version(file)
        self._write_ahead(file)
        if version == len(self._steps):
            return
        file.execute("BEGIN IMMEDIATE")
        # Noch einmal fragen: Während des Wartens kann ein anderer den Umstieg gemacht haben.
        version = self._version(file)
        if 0 < version < len(self._steps):
            self._keep_first()
        for step in self._steps[version:]:
            file.executescript(step)
        file.execute(f"PRAGMA user_version = {len(self._steps)}")
        file.execute("COMMIT")

    def _keep_first(self) -> None:
        """Eine Sicherung im alten Aufbau. Geht das nicht, bleibt er. Sie liegt immer neben
        `board.db`: Der Umstieg geschieht im ersten Programm, das die Datei öffnet, und soll nicht
        an einem Laufwerk hängen, das gerade fehlt."""
        backup = Backup.of(datetime.now(UTC), Occasion.LAYOUT)
        data = snapshot(self._path, self._patience)
        write(own_folder(self._path.parent) / file_of(backup), data)

    def _write_ahead(self, file: sqlite3.Connection) -> None:
        """Lesen und Schreiben stören einander so nicht. Das merkt sich die Datei.

        Schalten zwei zugleich um, wartet SQLite nicht von selbst, sondern sagt gleich „gesperrt“.
        """
        until = time.monotonic() + self._patience
        while file.execute("PRAGMA journal_mode").fetchone() == ("delete",):
            try:
                file.execute("PRAGMA journal_mode = WAL")
            except sqlite3.OperationalError:
                if time.monotonic() > until:
                    raise
                time.sleep(0.01)

    def _version(self, file: sqlite3.Connection) -> int:
        [version] = file.execute("PRAGMA user_version").fetchone()
        if version > len(self._steps):
            raise BoardError(sentence("cards.file_newer", file=NAME))
        return version


class BoardCopy(BoardFile):
    """Eine Sicherung zum Lesen. Auch ein alter Aufbau wird nur im Speicher ein neuer."""

    def __init__(self, data: bytes, steps: Sequence[str] = STEPS) -> None:
        super().__init__(Path(), steps)
        self._data = data

    def _connect(self, path: Path | str) -> sqlite3.Connection:
        return opened(self._data)

    def _keep_first(self) -> None:
        """Sie ist selbst eine Sicherung."""


class _Sheet(Sheet):
    def __init__(self, file: sqlite3.Connection, office: str) -> None:
        self._file = file
        self._office = office

    def contents(self) -> Contents:
        return self.as_left().hiding(self.laid_aside())

    def laid_aside(self) -> Collection[int]:
        last = self._file.execute(
            "SELECT id, what FROM entry WHERE office = ? AND number = ? AND what IN (?, ?)"
            " ORDER BY id DESC LIMIT 1",
            (self._office, OFFICE, What.MOVED_IN, What.MOVED_OUT),
        ).fetchone()
        if last is None or last[1] != What.MOVED_OUT:
            return frozenset()
        rows = self._file.execute(
            "SELECT number FROM (SELECT office, number FROM card"
            " UNION SELECT office, number FROM question) WHERE office = ? AND number NOT IN"
            " (SELECT number FROM entry WHERE office = ? AND id > ? AND what NOT IN (?, ?))",
            (self._office, self._office, last[0], *ALSO_LAID_ASIDE),
        )
        return frozenset(number for [number] in rows)

    def as_left(self) -> Contents:
        cards = self._file.execute(
            "SELECT number, title, description, done_when, files, needs, version, stage, place,"
            " priority, meant_for, holder, builders, reopened, hidden, known_as, benefit, effort,"
            " first_step, verdict, handed_in, commission, only_if, evidence FROM card"
            " WHERE office = ? ORDER BY number",
            (self._office,),
        )
        questions = self._file.execute(
            "SELECT number, text, background, answers, recommendation, asked_by, asked_at, card,"
            " answer, answered_at, version, hidden, known_as, files, meant_for, delivery"
            " FROM question WHERE office = ? ORDER BY number",
            (self._office,),
        )
        insights = self._file.execute(
            "SELECT number, kind, title, text, who, at, read, reason, proof, roles, question,"
            " outdated, replaced_by, origin, hidden, proposed"
            " FROM insight WHERE office = ? ORDER BY number",
            (self._office,),
        )
        return Contents(
            {row[0]: _card(row) for row in cards},
            {row[0]: _question(row) for row in questions},
            {row[0]: _insight(row) for row in insights},
        )

    def save_cards(self, cards: Iterable[Card]) -> None:
        self._file.executemany(
            "INSERT OR REPLACE INTO card"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    self._office,
                    card.number,
                    card.texts.title,
                    card.texts.description,
                    card.texts.done_when,
                    _json(card.texts.files),
                    _json(card.texts.needs),
                    card.version,
                    card.column.value,
                    card.place,
                    card.priority.value,
                    card.meant_for and _json((card.meant_for.name, card.meant_for.person)),
                    card.holder and _json(_actor_row(card.holder)),
                    _json([_actor_row(builder) for builder in card.builders]),
                    card.reopened,
                    card.hidden,
                    card.known_as,
                    card.texts.benefit,
                    card.texts.effort and card.texts.effort.value,
                    card.texts.first_step,
                    card.verdict and card.verdict.value,
                    card.handed_in and _json(_handed_in_row(card.handed_in)),
                    card.commission,
                    _json([(each.number, each.answers) for each in card.texts.only_if]),
                    card.evidence and _json(_evidence_row(card.evidence)),
                )
                for card in cards
            ],
        )

    def save_question(self, question: Question) -> None:
        self._file.execute(
            "INSERT OR REPLACE INTO question"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self._office,
                question.number,
                question.text,
                question.background,
                _json(question.answers),
                question.recommendation,
                _json(_actor_row(question.asked_by)),
                question.asked_at.timestamp(),
                question.card,
                question.answer,
                question.answered_at and question.answered_at.timestamp(),
                question.version,
                question.hidden,
                question.known_as,
                _json(question.files),
                question.meant_for,
                question.delivery and _json(_delivery_row(question.delivery)),
            ),
        )

    def save_insights(self, insights: Iterable[Insight]) -> None:
        self._file.executemany(
            "INSERT OR REPLACE INTO insight"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    self._office,
                    insight.number,
                    insight.kind.value,
                    insight.title,
                    insight.text,
                    _json(_actor_row(insight.by)),
                    insight.at.timestamp(),
                    insight.read.timestamp(),
                    insight.reason,
                    insight.proof,
                    _json(insight.roles),
                    insight.question,
                    insight.outdated,
                    insight.replaced_by,
                    insight.origin,
                    insight.hidden,
                    insight.proposed,
                )
                for insight in insights
            ],
        )

    def add(self, entry: Entry) -> None:
        self._file.execute(
            "INSERT INTO entry (office, number, at, who, what, text, before, files)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self._office,
                entry.number,
                entry.at.timestamp(),
                _json(_actor_row(entry.who)),
                entry.what.value,
                entry.text,
                _json(entry.before),
                _json(entry.files),
            ),
        )

    def latest(self, what: What) -> Sequence[Entry]:
        # Mit `max` nimmt SQLite auch die anderen Spalten aus der Zeile mit der größten Zeit.
        rows = self._file.execute(
            "SELECT number, max(at), who, text, files FROM entry WHERE office = ? AND what = ?"
            " GROUP BY number, who",
            (self._office, what.value),
        )
        return [
            Entry(number, _moment(at), _actor(who), what, text, files=_names(files))
            for number, at, who, text, files in rows
        ]

    def every(self, whats: Collection[What]) -> Sequence[Entry]:
        rows = self._file.execute(
            "SELECT number, at, who, what, text, before, files FROM entry WHERE office = ?"
            " AND what IN (SELECT value FROM json_each(?)) ORDER BY id",
            (self._office, _json([what.value for what in whats])),
        )
        return [
            Entry(
                number,
                _moment(at),
                _actor(who),
                What(what),
                text,
                json.loads(before),
                _names(files),
            )
            for number, at, who, what, text, before, files in rows
        ]

    def last_change(self, besides: Collection[What]) -> int:
        [found] = self._file.execute(
            "SELECT coalesce(max(id), 0) FROM entry WHERE office = ?"
            " AND what NOT IN (SELECT value FROM json_each(?))",
            (self._office, _json([what.value for what in besides])),
        ).fetchone()
        return found

    def entries(self, number: int) -> Sequence[Entry]:
        # Was aus einer Sicherung dazukommt, ist älter als seine Zeile. Beim Büro selbst zählt, was
        # zuletzt geschah, auch wenn die Uhr inzwischen zurückgestellt wurde, wie in `changes`.
        rows = self._file.execute(
            "SELECT at, who, what, text, before, files FROM entry WHERE office = ? AND number = ?"
            " ORDER BY iif(number = ?, 0, at), id",
            (self._office, number, OFFICE),
        )
        return [
            Entry(
                number,
                _moment(at),
                _actor(who),
                What(what),
                text,
                json.loads(before),
                tuple(json.loads(files)),
            )
            for at, who, what, text, before, files in rows
        ]

    def reforms(self) -> Sequence[Reform]:
        rows = self._file.execute(
            "SELECT number, change, who, since, measure, own, per, enough, better, occasions,"
            " left_out, hints, filed, rule FROM reform WHERE office = ? ORDER BY number",
            (self._office,),
        )
        return [_reform(row) for row in rows]

    def save_reform(self, reform: Reform) -> None:
        filed = reform.filed
        self._file.execute(
            "INSERT OR REPLACE INTO reform VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self._office,
                reform.number,
                reform.change,
                _json(_actor_row(reform.by)),
                reform.since and reform.since.timestamp(),
                reform.measure and reform.measure.value,
                reform.own,
                reform.per,
                reform.enough,
                reform.better.value,
                _json([(e.text, e.value, e.at.timestamp(), e.before) for e in reform.occasions]),
                _json(
                    [
                        (each.case, each.why, _actor_row(each.who), each.at.timestamp())
                        for each in reform.left_out
                    ]
                ),
                _json(
                    [(e.text, _actor_row(e.who), e.at.timestamp()) for e in reform.hints],
                ),
                filed
                and _json(
                    (
                        filed.round,
                        filed.change,
                        filed.measure,
                        filed.before,
                        filed.after,
                        filed.verdict,
                    )
                ),
                reform.rule and _json(_rule_row(reform.rule)),
            ),
        )

    def observations(self) -> Sequence[Observation]:
        rows = self._file.execute(
            "SELECT number, way, text, who, at, proof, roles, voices, reached, insight, closed,"
            " reform FROM observation WHERE office = ? ORDER BY number",
            (self._office,),
        )
        return [_observation(row) for row in rows]

    def save_observations(self, observations: Iterable[Observation]) -> None:
        self._file.executemany(
            "INSERT OR REPLACE INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    self._office,
                    each.number,
                    each.way.value,
                    each.text,
                    _json(_actor_row(each.by)),
                    each.at.timestamp(),
                    each.proof,
                    _json(each.roles),
                    _json(
                        [
                            (_actor_row(one.by), one.at.timestamp(), one.text, one.proof)
                            for one in each.voices
                        ]
                    ),
                    _json(
                        [
                            (one.role, _actor_row(one.who), one.at.timestamp())
                            for one in each.reached
                        ]
                    ),
                    each.insight,
                    each.closed
                    and _json(
                        (
                            _actor_row(each.closed.who),
                            each.closed.at.timestamp(),
                            each.closed.reason,
                        )
                    ),
                    each.reform,
                )
                for each in observations
            ],
        )

    def commissions(self) -> Sequence[Commission]:
        rows = self._file.execute(
            "SELECT number, text, at, hidden, split FROM commission"
            " WHERE office = ? ORDER BY number",
            (self._office,),
        )
        return [
            Commission(number, text, _moment(at), bool(hidden), split)
            for number, text, at, hidden, split in rows
        ]

    def save_commissions(self, commissions: Iterable[Commission]) -> None:
        self._file.executemany(
            "INSERT OR REPLACE INTO commission VALUES (?, ?, ?, ?, ?, ?)",
            [
                (self._office, each.number, each.text, each.at.timestamp(), each.hidden, each.split)
                for each in commissions
            ],
        )

    def meetings(self) -> Sequence[Meeting]:
        rows = self._file.execute(
            "SELECT number, begun, stage, ended, moderator, looks, verdict, summary, conflicts,"
            " said, reform, rhythm, measured, spent, declined"
            " FROM meeting WHERE office = ? ORDER BY number",
            (self._office,),
        )
        return [_meeting(row) for row in rows]

    def save_meeting(self, meeting: Meeting) -> None:
        self._file.execute(
            "INSERT OR REPLACE INTO meeting VALUES"
            " (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self._office,
                meeting.number,
                meeting.begun.timestamp(),
                meeting.stage.value,
                meeting.ended and meeting.ended.timestamp(),
                meeting.moderator and _json(_actor_row(meeting.moderator)),
                _json([(each.number, each.change, each.verdict.value) for each in meeting.looks]),
                meeting.verdict,
                meeting.summary,
                meeting.conflicts,
                _json([(each.role, each.text) for each in meeting.said]),
                meeting.reform,
                meeting.rhythm,
                meeting.measured,
                meeting.spent,
                meeting.declined,
            ),
        )

    def guidelines(self) -> Sequence[Guideline]:
        rows = self._file.execute(
            "SELECT number, key, text, who, since, roles, place, standing, version, edition,"
            " decided FROM guideline WHERE office = ? ORDER BY number",
            (self._office,),
        )
        return [_guideline(row) for row in rows]

    def save_guidelines(self, guidelines: Iterable[Guideline]) -> None:
        self._file.executemany(
            "INSERT OR REPLACE INTO guideline VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    self._office,
                    each.number,
                    each.key,
                    each.text,
                    _json(_actor_row(each.by)),
                    each.since.timestamp(),
                    _json(each.roles),
                    each.place,
                    each.standing.value,
                    each.version,
                    each.edition,
                    each.decided and _json(_decided_row(each.decided)),
                )
                for each in guidelines
            ],
        )

    def heard(self) -> Mapping[str, Heard]:
        rows = self._file.execute(
            "SELECT person, known, spared, pace FROM heard WHERE office = ?", (self._office,)
        )
        return {
            person: Heard(_editions(known), _editions(spared), _pace(pace))
            for person, known, spared, pace in rows
        }

    def save_heard(self, person: str, heard: Heard) -> None:
        pace = heard.pace and _json((heard.pace.on, heard.pace.at_once))
        self._file.execute(
            "INSERT OR REPLACE INTO heard VALUES (?, ?, ?, ?, ?)",
            (self._office, person, _json(heard.known), _json(heard.spared), pace),
        )

    def forget_heard(self) -> None:
        self._file.execute("DELETE FROM heard WHERE office = ?", (self._office,))

    def pace(self) -> Pace | None:
        row = self._file.execute(
            "SELECT alone, at_once FROM pace WHERE office = ?", (self._office,)
        ).fetchone()
        return Pace(bool(row[0]), row[1]) if row else None

    def save_pace(self, pace: Pace) -> None:
        self._file.execute(
            "INSERT OR REPLACE INTO pace VALUES (?, ?, ?)", (self._office, pace.on, pace.at_once)
        )

    def lead_decides(self) -> bool:
        row = self._file.execute(
            "SELECT lead_decides FROM entrusted WHERE office = ?", (self._office,)
        ).fetchone()
        return bool(row and row[0])

    def save_lead_decides(self, decides: bool) -> None:
        self._file.execute(
            "INSERT OR REPLACE INTO entrusted VALUES (?, ?)", (self._office, decides)
        )

    def recurring(self) -> Sequence[Recurring]:
        rows = self._file.execute(
            "SELECT number, title, description, done_when, role, priority, every, day, at, since,"
            " seen, card, paused, version FROM recurring WHERE office = ? ORDER BY number",
            (self._office,),
        )
        return [_recurring(row) for row in rows]

    def save_recurring(self, recurring: Iterable[Recurring]) -> None:
        self._file.executemany(
            "INSERT OR REPLACE INTO recurring VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    self._office,
                    each.number,
                    each.wanted.title,
                    each.wanted.description,
                    each.wanted.done_when,
                    each.wanted.role,
                    each.wanted.priority.value,
                    each.wanted.schedule.every.value,
                    each.wanted.schedule.day,
                    each.wanted.schedule.at.isoformat("minutes"),
                    each.since.timestamp(),
                    each.seen.isoformat(),
                    each.card,
                    each.paused,
                    each.version,
                )
                for each in recurring
            ],
        )

    def remove_recurring(self, number: int) -> None:
        self._file.execute(
            "DELETE FROM recurring WHERE office = ? AND number = ?", (self._office, number)
        )

    def figures(self) -> Mapping[int, Figures]:
        rows = self._file.execute(
            "SELECT number, done, held, messages, spent, read FROM figures WHERE office = ?",
            (self._office,),
        )
        return {number: Figures(_moment(done), *rest) for number, done, *rest in rows}

    def save_figures(self, number: int, figures: Figures) -> None:
        self._file.execute(
            "INSERT OR REPLACE INTO figures VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                self._office,
                number,
                figures.done.timestamp(),
                figures.held,
                figures.messages,
                figures.spent,
                figures.read,
            ),
        )

    def roster(self) -> Roster:
        rows = self._file.execute(
            "SELECT name, does, earlier FROM role WHERE office = ? ORDER BY place", (self._office,)
        )
        return tuple(
            BoardRole(name, does, tuple(json.loads(earlier))) for name, does, earlier in rows
        )

    def save_roster(self, roster: Roster) -> None:
        self._file.execute("DELETE FROM role WHERE office = ?", (self._office,))
        self._file.executemany(
            "INSERT INTO role VALUES (?, ?, ?, ?, ?)",
            [
                (self._office, place, each.name, each.does, _json(each.earlier))
                for place, each in enumerate(roster)
            ],
        )

    def rename_in_handovers(self, names: Mapping[str, str]) -> None:
        rows = self._file.execute(
            "SELECT DISTINCT who FROM entry WHERE office = ? AND what = ?",
            (self._office, What.HANDED_OVER),
        ).fetchall()
        for [who] in rows:
            actor = _actor(who)
            if name := names.get((actor.role or "").casefold()):
                self._file.execute(
                    "UPDATE entry SET who = ? WHERE office = ? AND what = ? AND who = ?",
                    (
                        _json(_actor_row(replace(actor, role=name))),
                        self._office,
                        What.HANDED_OVER,
                        who,
                    ),
                )


def _card(row: Sequence[Any]) -> Card:
    number, title, description, done_when, files, needs, version, *rest = row
    stage, place, priority, meant_for, holder, builders, reopened, hidden, known_as, *rest = rest
    benefit, effort, first_step, verdict, handed_in, commission, only_if, evidence = rest
    return Card(
        number=number,
        texts=Texts(
            title,
            description,
            done_when,
            tuple(json.loads(files)),
            tuple(json.loads(needs)),
            benefit,
            Effort(effort) if effort else None,
            first_step,
            tuple(OnlyIf(at, tuple(answers)) for at, answers in json.loads(only_if)),
        ),
        version=version,
        column=Column(stage),
        place=place,
        priority=Priority(priority),
        # Frühere Fassungen ließen eine Karte für den Prüfer zu.
        meant_for=for_someone(Meant(*json.loads(meant_for))) if meant_for else None,
        holder=_actor(holder) if holder else None,
        builders=tuple(Actor(*builder) for builder in json.loads(builders)),
        reopened=reopened,
        hidden=bool(hidden),
        known_as=known_as,
        verdict=Verdict(verdict) if verdict else None,
        handed_in=_handed_in(*json.loads(handed_in)) if handed_in else None,
        evidence=_evidence(*json.loads(evidence)) if evidence else None,
        commission=commission,
    )


def _evidence_row(each: Evidence) -> tuple[object, ...]:
    made = [(one.commit, one.title) for one in each.made]
    return each.proof, each.reason, each.lacks, each.doubts, made, each.commits, each.files


def _evidence(
    proof: str,
    reason: str,
    lacks: Sequence[str],
    doubts: Sequence[str],
    made: Sequence[Sequence[str]],
    commits: int,
    files: int,
) -> Evidence:
    return Evidence(
        proof,
        reason,
        tuple(map(Lack, lacks)),
        tuple(map(Doubt, doubts)),
        tuple(Made(*one) for one in made),
        commits,
        files,
    )


def _handed_in_row(each: HandedIn) -> tuple[object, ...]:
    tip = each.tip and (each.tip.commit, each.tip.branch)
    return tip, each.reached.reach.value, each.reached.files


def _handed_in(tip: Sequence[str] | None, reach: str, files: Sequence[str]) -> HandedIn:
    return HandedIn(Tip(*tip) if tip else None, Whereabouts(Reach(reach), tuple(files)))


def _question(row: Sequence[Any]) -> Question:
    number, text, background, answers, recommendation, asked_by, asked_at, *rest = row
    card, answer, answered_at, version, hidden, known_as, files, meant_for, delivery = rest
    return Question(
        number=number,
        text=text,
        background=background,
        answers=tuple(json.loads(answers)),
        recommendation=recommendation,
        asked_by=_actor(asked_by),
        asked_at=_moment(asked_at),
        card=card,
        answer=answer,
        answered_at=None if answered_at is None else _moment(answered_at),
        version=version,
        hidden=bool(hidden),
        known_as=known_as,
        files=tuple(json.loads(files)),
        meant_for=meant_for,
        delivery=_delivery(*json.loads(delivery)) if delivery else None,
    )


def _delivery_row(each: Delivery) -> tuple[object, ...]:
    to, at = each.to and _actor_row(each.to), each.at and each.at.timestamp()
    return each.stand.value, to, at, each.mailbox, each.letter, each.read, each.told


def _delivery(stand: str, to: Sequence[Any] | None, at: float | None, *rest: Any) -> Delivery:
    who, when = Actor(*to) if to else None, None if at is None else _moment(at)
    return Delivery(Stand(stand), who, when, *rest)


def _reform(row: Sequence[Any]) -> Reform:
    number, change, who, since, measure, own, per, enough, better, *lists, filed, rule = row
    occasions, left_out, hints = map(json.loads, lists)
    return Reform(
        number=number,
        change=change,
        by=_actor(who),
        since=None if since is None else _moment(since),
        measure=Measure(measure) if measure else None,
        own=own,
        per=per,
        enough=enough,
        better=Better(better),
        occasions=tuple(
            OwnCase(text, value, _moment(at), before) for text, value, at, before in occasions
        ),
        left_out=tuple(
            LeftOut(case, why, Actor(*by), _moment(at)) for case, why, by, at in left_out
        ),
        hints=tuple(Hint(text, Actor(*by), _moment(at)) for text, by, at in hints),
        filed=Filed(*json.loads(filed)) if filed else None,
        rule=_rule(json.loads(rule)) if rule else None,
    )


def _guideline(row: Sequence[Any]) -> Guideline:
    number, key, text, who, since, roles, place, standing, version, edition, decided = row
    return Guideline(
        number=number,
        key=key,
        text=text,
        by=_actor(who),
        since=_moment(since),
        roles=_names(roles),
        place=place,
        standing=Standing(standing),
        version=version,
        edition=edition,
        decided=_decided(json.loads(decided)) if decided else None,
    )


def _recurring(row: Sequence[Any]) -> Recurring:
    number, title, description, done_when, role, priority, every, day, at, *rest = row
    since, seen, card, is_paused, version = rest
    schedule = Schedule(Every(every), day, wall_time.fromisoformat(at))
    role = "" if is_examiner(role) else role  # Wie bei den Karten: Dann verteilt sie die Leitung.
    return Recurring(
        number=number,
        wanted=Wanted(title, schedule, description, done_when, role, Priority(priority)),
        since=_moment(since),
        seen=date.fromisoformat(seen),
        card=card,
        paused=bool(is_paused),
        version=version,
    )


def _editions(text: str) -> Mapping[int, int]:
    """JSON kennt als Schlüssel nur Text."""
    return {int(number): edition for number, edition in json.loads(text).items()}


def _pace(text: str | None) -> Pace | None:
    return Pace(*json.loads(text)) if text else None


def _decided_row(decided: Decided) -> tuple[object, ...]:
    return _actor_row(decided.who), decided.at.timestamp(), decided.reason


def _decided(row: Sequence[Any]) -> Decided:
    who, at, reason = row
    return Decided(Actor(*who), _moment(at), reason)


def _rule_row(rule: Rule) -> dict[str, object]:
    """Mit Namen: Es sind viele Felder, und später kommen wohl noch welche dazu."""
    return {
        "meeting": rule.meeting,
        "standing": rule.standing.value,
        "roles": rule.roles,
        "sources": rule.sources,
        "helped": rule.helped,
        "cases": rule.cases,
        "reached": [(e.role, _actor_row(e.who), e.at.timestamp()) for e in rule.reached],
        "measured": rule.measured,
        "spared": rule.spared,
        "owed": [_actor_row(each) for each in rule.owed],
        "decided": rule.decided and _decided_row(rule.decided),
        "place": rule.place,
    }


def _rule(row: Mapping[str, Any]) -> Rule:
    decided = row["decided"]
    return Rule(
        meeting=row["meeting"],
        standing=Standing(row["standing"]),
        roles=tuple(row["roles"]),
        sources=tuple(row["sources"]),
        helped=row["helped"],
        cases=row["cases"],
        reached=tuple(Reached(role, Actor(*who), _moment(at)) for role, who, at in row["reached"]),
        measured=row["measured"],
        spared=tuple(row["spared"]),
        owed=tuple(Actor(*who) for who in row["owed"]),
        decided=_decided(decided) if decided else None,
        place=row.get("place"),
    )


def _meeting(row: Sequence[Any]) -> Meeting:
    number, begun, stage, ended, moderator, looks, verdict, summary, conflicts, said, *rest = row
    reform, rhythm, measured, spent, declined = rest
    return Meeting(
        number=number,
        begun=_moment(begun),
        stage=Stage(stage),
        ended=None if ended is None else _moment(ended),
        moderator=_actor(moderator) if moderator else None,
        looks=tuple(Look(at, change, Found(found)) for at, change, found in json.loads(looks)),
        verdict=verdict,
        summary=summary,
        conflicts=conflicts,
        said=tuple(Said(role, text) for role, text in json.loads(said)),
        reform=reform,
        rhythm=rhythm,
        measured=bool(measured),
        spent=spent,
        declined=bool(declined),
    )


def _insight(row: Sequence[Any]) -> Insight:
    number, kind, title, text, who, at, read, reason, proof, roles, question, *rest = row
    outdated, replaced_by, origin, hidden, proposed = rest
    return Insight(
        number=number,
        kind=Kind(kind),
        title=title,
        text=text,
        by=_actor(who),
        at=_moment(at),
        read=_moment(read),
        reason=reason,
        proof=proof,
        roles=tuple(json.loads(roles)),
        question=question,
        outdated=bool(outdated),
        replaced_by=replaced_by,
        origin=origin,
        hidden=bool(hidden),
        proposed=bool(proposed),
    )


def _observation(row: Sequence[Any]) -> Observation:
    number, way, text, who, at, proof, roles, voices, reached, insight, closed, reform = row
    return Observation(
        number=number,
        way=Way(way),
        text=text,
        by=_actor(who),
        at=_moment(at),
        proof=proof,
        roles=tuple(json.loads(roles)),
        voices=tuple(
            Voice(Actor(*by), _moment(when), said, why)
            for by, when, said, why in json.loads(voices)
        ),
        reached=tuple(
            Reached(role, Actor(*to), _moment(when)) for role, to, when in json.loads(reached)
        ),
        insight=insight,
        closed=_closing(*json.loads(closed)) if closed else None,
        reform=reform,
    )


def _closing(who: Sequence[Any], at: float, reason: str) -> Closing:
    return Closing(Actor(*who), _moment(at), reason)


def _actor_row(actor: Actor) -> tuple[str, str, str | None]:
    return actor.id, actor.name, actor.role


@lru_cache(maxsize=1024)
def _actor(text: str) -> Actor:
    """Gemerkt, wie `_names`: An tausenden Einträgen stehen dieselben paar Personen, und ihr
    JSON immer neu zu lesen kostete die Suche ein Viertel ihrer Zeit (docs/adr/0076)."""
    return Actor(*json.loads(text))


@lru_cache(maxsize=1024)
def _names(text: str) -> tuple[str, ...]:
    return tuple(json.loads(text))


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _moment(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC).astimezone()
