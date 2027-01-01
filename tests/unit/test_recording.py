"""Was das Büro aufschreibt, verdichtet auf Minuten, und wo es liegt."""

import logging
import sqlite3
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest

from officorama.verlauf.adapters.history_file import NAME, HistoryFile
from officorama.verlauf.application.recorder import Recorder
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import (
    MACHINE,
    WHOLE,
    Chapter,
    HistoryError,
    Load,
    LoadRow,
    Look,
    Mark,
    MarkKind,
    MinuteLoad,
    Notebook,
    Present,
    Said,
    Stretch,
)
from officorama.verlauf.ports.sources import ProgramTime, Watched
from officorama.verlauf.ports.storage import Round

BEGIN = datetime.fromisoformat("2026-12-28T10:00:00+01:00")
PROJECT = "E:\\Mein Spiel"
SECOND = timedelta(seconds=1)
HOUR = Period(BEGIN, BEGIN + 3600 * SECOND)
NOTHING = Chapter((), (), ())


def look(
    second: float, condition: str | None = "arbeitet", cpu: float = 10, godot: float = 0
) -> Look:
    people = (Present("p1", PROJECT, "Spiel", condition),) if condition else ()
    loads = [LoadRow(MACHINE, WHOLE, Load(cpu, 100, 0, 5))]
    if godot:
        loads.append(LoadRow("p1", "Godot", Load(godot, 50, 1)))
    return Look(BEGIN + second * SECOND, people, tuple(loads))


def stretch(condition: str, begin: float, end: float) -> Stretch:
    return Stretch("p1", condition, BEGIN + begin * SECOND, BEGIN + end * SECOND)


def test_a_minute_is_saved_when_the_next_begins() -> None:
    notebook = Notebook()
    assert notebook.take() is None
    assert notebook.add(look(50, cpu=99)) is None  # Wie lange das schon so war, weiß keiner.
    assert notebook.add(look(54, cpu=10, godot=20)) is None
    assert notebook.add(look(56, "wartet", cpu=40)) is None
    chapter = notebook.add(look(60, "wartet"))
    assert chapter
    assert chapter.people == (Present("p1", PROJECT, "Spiel", "wartet"),)
    assert chapter.stretches == (stretch("arbeitet", 50, 56), stretch("wartet", 56, 56))
    assert chapter.loads == (
        MinuteLoad(BEGIN, MACHINE, WHOLE, 6, Load(20, 100, 0, 5)),
        MinuteLoad(BEGIN, "p1", "Godot", 4, Load(20, 50, 1)),
    )
    later = notebook.take()
    assert later
    assert later.stretches == (stretch("wartet", 56, 60),)
    assert [each.seconds for each in later.loads] == [4]


def test_when_the_computer_slept_that_time_does_not_count() -> None:
    notebook = Notebook()
    for second in (0, 10, 21, 15, 17):  # Danach stellt jemand die Uhr zurück.
        notebook.add(look(second))
    chapter = notebook.take()
    assert chapter
    assert chapter.stretches == (
        stretch("arbeitet", 0, 10),
        stretch("arbeitet", 21, 21),
        stretch("arbeitet", 15, 17),
    )
    assert [each.seconds for each in chapter.loads] == [12]


def test_who_leaves_is_no_longer_in_a_condition() -> None:
    notebook = Notebook()
    for second, condition in ((0, "arbeitet"), (5, None), (8, "arbeitet")):
        notebook.add(look(second, condition))
    chapter = notebook.take()
    assert chapter
    assert chapter.stretches == (stretch("arbeitet", 0, 5), stretch("arbeitet", 8, 8))


def rows(folder: Path, query: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(folder / NAME)) as file:
        return file.execute(query).fetchall()


def said(second: float, text: str = "Der Platz ist frei") -> Said:
    return Said(BEGIN + second * SECOND, PROJECT, "p1", "p2", text)


def test_a_restart_within_a_minute_adds_to_it(tmp_path: Path) -> None:
    for begin in (0, 20):
        recorder = Recorder(HistoryFile(tmp_path))
        for second in (0, 5, 10):
            recorder.see(look(begin + second, cpu=begin, godot=begin))
        recorder.flush()
        recorder.flush()
    recorder = Recorder(HistoryFile(tmp_path))
    recorder.flush()  # Ohne einen einzigen Blick gibt es nichts zu speichern.
    assert rows(tmp_path, "SELECT subject, program, seconds, cpu FROM load") == [
        (MACHINE, WHOLE, 20, 10),
        ("p1", "Godot", 10, 20),
    ]
    assert rows(tmp_path, "SELECT end - begin FROM condition") == [(10,), (10,)]
    other_name = "e:/Mein Spiel/"
    expected = Watched(20, (ProgramTime("Spiel", "Godot", 10),))
    assert HistoryFile(tmp_path).watched(other_name, HOUR) == expected
    assert HistoryFile(tmp_path).watched("E:\\Anderes", HOUR) == Watched(20)
    before = Period(BEGIN - 3600 * SECOND, BEGIN)
    assert HistoryFile(tmp_path).watched(PROJECT, before) == Watched(0)


def test_only_the_beginning_of_a_message_is_kept(tmp_path: Path) -> None:
    recorder = Recorder(HistoryFile(tmp_path))
    recorder.see(look(0), [said(0), said(0, "Sehr lang. " * 200)])
    recorder.see(look(60), [said(60, "Erst mit der nächsten Minute")])
    [(first,), (long,)] = rows(tmp_path, "SELECT text FROM message ORDER BY rowid")
    assert first == "Der Platz ist frei"
    assert isinstance(long, str)
    assert len(long) < 200


def test_after_30_days_all_but_the_rounds_is_gone(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    recorder = Recorder(history)
    recorder.see(look(0), [said(0)])
    recorder.see(look(5))
    recorder.flush()
    history.keep(Round(PROJECT, 3, BEGIN, BEGIN, None))
    day = 24 * 3600
    recorder.see(look(30 * day - 60, None))
    tables = ("person", "condition", "load", "message", "round")
    assert [len(rows(tmp_path, f"SELECT * FROM {name}")) for name in tables] == [1, 1, 1, 1, 1]  # noqa: S608
    recorder.see(look(31 * day, None))
    assert [len(rows(tmp_path, f"SELECT * FROM {name}")) for name in tables] == [0, 0, 0, 0, 1]  # noqa: S608


def mark(second: float, kind: MarkKind = MarkKind.DONE, key: str = "1", **values: Any) -> Mark:
    base: dict[str, Any] = {"person": "p1", "text": "Tor gebaut"} | values
    return Mark(BEGIN + second * SECOND, PROJECT, kind, key, **base)


def test_the_same_thing_is_marked_once_when_it_was_first_seen(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    for start in (0, 300):  # Auch nach einem Neustart.
        recorder = Recorder(history)
        recorder.see(look(start), (), [mark(start), mark(start, MarkKind.QUESTION, text="Rot?")])
        recorder.see(look(start + 1), (), [mark(start + 1)])
        recorder.see(look(start + 2), (), [mark(start + 2, person=None)])
        recorder.see(look(start + 3), (), [mark(start + 3, person=None)])
        recorder.see(look(start + 4), (), [mark(start + 4, person=None, text="Tor fertig")])
        recorder.flush()
    assert history.marks(PROJECT, HOUR) == [
        mark(0, text="Tor fertig"),
        mark(0, MarkKind.QUESTION, text="Rot?"),
    ]


@pytest.mark.parametrize("restarted", [False, True])
@pytest.mark.parametrize("saved", [False, True])
def test_a_commit_stays_with_who_made_it(tmp_path: Path, restarted: bool, saved: bool) -> None:
    """Auch wenn sie gegangen ist und jemand anderes in ihrem Worktree arbeitet."""
    history = HistoryFile(tmp_path)
    recorder = Recorder(history)

    def see(second: float, person: str | None) -> None:
        recorder.see(look(second), (), [mark(0, MarkKind.COMMIT, person=person)])
        if saved:
            recorder.flush()

    see(0, None)  # Beim ersten Blick wusste es noch niemand.
    see(1, "grafik")
    if restarted:
        recorder.flush()
        recorder = Recorder(history)
    for second, person in enumerate((None, "spiel", None), 2):
        see(second, person)
    recorder.flush()
    assert history.marks(PROJECT, HOUR) == [mark(0, MarkKind.COMMIT, person="grafik")]


def test_done_again_counts_from_then_on(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    recorder = Recorder(history)
    recorder.see(look(0), (), [mark(0)])
    recorder.see(look(60), (), [mark(60)])
    recorder.see(look(120), (), [mark(120, again=True)])
    recorder.see(look(122), (), [mark(122, text="Tor, zweite Fassung")])
    recorder.flush()
    assert history.marks(PROJECT, HOUR) == [mark(120, text="Tor, zweite Fassung")]
    # Fertig gemacht hat es diesmal jemand anderes, und dabei bleibt es.
    recorder.see(look(180), (), [mark(180, person="p2", again=True)])
    recorder.see(look(182), (), [mark(182, person="p1")])
    recorder.flush()
    assert history.marks(PROJECT, HOUR) == [mark(180, person="p2")]


def test_after_30_days_only_what_was_done_or_asked_is_still_known(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    recorder = Recorder(history)
    recorder.see(look(0), (), [mark(0, kind) for kind in MarkKind])
    recorder.see(look(60))
    recorder.see(look(31 * 24 * 3600))
    left = {each.kind for each in history.marks(PROJECT, HOUR)}
    assert left == {MarkKind.DONE, MarkKind.QUESTION}


def make_old(folder: Path, more: str = "") -> None:
    """Macht aus der Datei eine der Version 1, noch ohne Marken."""
    with closing(sqlite3.connect(folder / NAME)) as file, file:
        file.executescript(f"DROP TABLE mark; PRAGMA user_version = 1; {more}")


def state(folder: Path) -> tuple[object, ...]:
    """Version, Zahl der Runden, Zahl der Marken."""
    [(version,)] = rows(folder, "PRAGMA user_version")
    [counts] = rows(folder, "SELECT (SELECT count(*) FROM round), (SELECT count(*) FROM mark)")
    return version, *counts


def test_a_file_from_before_the_marks_keeps_everything_and_gets_them(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    third = Round(PROJECT, 3, BEGIN, BEGIN, None)
    history.keep(third)
    recorder = Recorder(history)
    recorder.see(look(0), [said(0)])
    recorder.see(look(60))
    make_old(tmp_path)
    # Zwei Programme öffnen dieselbe alte Datei, danach noch einmal eines.
    for second, each in enumerate((HistoryFile(tmp_path), HistoryFile(tmp_path), history)):
        again = Recorder(each)
        again.see(look(120 + second), (), [mark(120 + second)])
        again.flush()
    assert history.rounds(PROJECT) == [third]
    assert history.marks(PROJECT, HOUR) == [mark(120)]
    assert len(history.said(PROJECT, HOUR)) == 1
    assert rows(tmp_path, "PRAGMA user_version") == [(2,)]


def test_programs_opening_an_old_file_at_once_all_get_their_marks_in(tmp_path: Path) -> None:
    HistoryFile(tmp_path).keep(Round(PROJECT, 3, BEGIN, BEGIN, None))
    make_old(tmp_path)
    start = Barrier(4)

    def write(second: int) -> None:
        start.wait(10)
        HistoryFile(tmp_path).save(NOTHING, (), [mark(second, key=str(second))])

    with ThreadPoolExecutor(4) as programs:
        list(programs.map(write, range(4)))
    assert state(tmp_path) == (2, 1, 4)


def test_an_upgrade_that_breaks_off_leaves_the_old_file_and_is_made_up_for(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    history.keep(Round(PROJECT, 3, BEGIN, BEGIN, None))
    make_old(tmp_path, "CREATE INDEX mark ON person (name);")  # Der Name ist besetzt.
    with pytest.raises(HistoryError, match="lässt sich nicht schreiben"):
        history.save(NOTHING, (), [mark(0)])
    assert rows(tmp_path, "PRAGMA user_version") == [(1,)]
    assert rows(tmp_path, "SELECT count(*) FROM round") == [(1,)]
    with closing(sqlite3.connect(tmp_path / NAME)) as file, file:
        file.execute("DROP INDEX mark")
    history.save(NOTHING, (), [mark(0)])
    assert state(tmp_path) == (2, 1, 1)


def test_what_can_be_read_of_a_day(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    assert (history.first(), history.names(), history.marks(PROJECT, HOUR)) == (None, {}, [])
    recorder = Recorder(history)
    recorder.see(look(0), [said(0)])
    recorder.see(look(5))
    recorder.see(look(60, "wartet"))
    recorder.flush()
    assert history.first() == BEGIN
    assert history.names() == {"p1": "Spiel"}
    assert history.measured(HOUR) == [BEGIN]
    assert history.stretches(HOUR) == history.stretches(HOUR, "e:/mein spiel/") != []
    assert history.stretches(HOUR, "E:\\Anderes") == []
    assert [each.text for each in history.said(PROJECT, HOUR)] == ["Der Platz ist frei"]
    later = Period(HOUR.end, HOUR.end + 60 * SECOND)
    assert (history.measured(later), history.stretches(later), history.said(PROJECT, later)) == (
        [],
        [],
        [],
    )


def test_a_round_is_kept_as_it_was_first(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    assert history.rounds(PROJECT) == []
    assert history.watched(PROJECT, HOUR) == Watched(0)
    assert not (tmp_path / NAME).exists()  # Lesen legt nichts an.
    third = Round(PROJECT, 3, BEGIN, BEGIN, None)
    fourth = Round(PROJECT, 4, BEGIN, BEGIN + 60 * SECOND, '{"projekt": "Größe"}')
    history.keep(fourth)
    history.keep(third)
    history.keep(Round(PROJECT, 4, BEGIN, BEGIN, "anders"))
    history.keep(Round("E:\\Anderes", 4, BEGIN, BEGIN, None))
    assert history.rounds(PROJECT) == [third, fourth]


def test_a_failed_save_leaves_nothing_behind(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    recorder = Recorder(history)
    recorder.see(look(0), [said(0)])
    with closing(sqlite3.connect(tmp_path / NAME)) as file, file:
        file.execute("DROP TABLE message")
    with pytest.raises(HistoryError, match="lässt sich nicht schreiben"):
        recorder.see(look(60))
    assert (tmp_path / NAME).exists()  # Nicht beschädigt, also bleibt die Datei.
    assert rows(tmp_path, "SELECT * FROM person") == []


def test_what_could_not_be_saved_comes_with_the_next_minute(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    full = [False]

    class FullDisk(HistoryFile):
        def save(self, chapter: Chapter, messages: Sequence[Said], marks: Sequence[Mark]) -> None:
            if full[0]:
                raise HistoryError("Platte voll")
            super().save(chapter, messages, marks)

    recorder = Recorder(FullDisk(tmp_path))
    done = [mark(5), mark(5, MarkKind.COMMIT)]
    recorder.see(look(0))
    recorder.see(look(5), [said(5)], done)
    full[0] = True
    with pytest.raises(HistoryError):
        # Auch was dieser Blick selbst bringt, darf nicht mit untergehen.
        recorder.see(look(60), [said(60, "Zweite")], [mark(60), mark(60, key="2")])
    with pytest.raises(HistoryError):
        recorder.flush()
    full[0] = False
    recorder.see(look(62), (), [mark(62), mark(62, key="2")])
    recorder.flush()
    assert history.marks(PROJECT, HOUR) == [*reversed(done), mark(60, key="2")]
    assert [each.text for each in history.said(PROJECT, HOUR)] == ["Der Platz ist frei", "Zweite"]


def test_half_an_emoji_does_not_stop_the_record(tmp_path: Path) -> None:
    """So kommt es aus Protokollen, wenn ein Text mitten im Zeichen abgeschnitten wurde."""
    half = "Fertig \ud83d"
    history = HistoryFile(tmp_path)
    for start in (0, 120):  # Auch nach einem Neustart erkennt es dieselbe Frage.
        recorder = Recorder(history)
        seen = replace(look(start), people=(Present("p1", PROJECT, half, "arbeitet"),))
        question = mark(start, MarkKind.QUESTION, key=half, text=half)
        recorder.see(seen, [said(start, half)], [question])
        recorder.see(look(start + 60))
    whole = "Fertig \ufffd"
    assert [each.text for each in history.said(PROJECT, HOUR)] == [whole, whole]
    assert history.marks(PROJECT, HOUR) == [mark(0, MarkKind.QUESTION, key=whole, text=whole)]


def test_what_nobody_expected_is_not_tried_again_and_again(tmp_path: Path) -> None:
    saved: list[Sequence[Said]] = []

    class Broken(HistoryFile):
        def save(self, chapter: Chapter, messages: Sequence[Said], marks: Sequence[Mark]) -> None:
            if any(each.text == "kaputt" for each in messages):
                raise TypeError
            saved.append(messages)

    recorder = Recorder(Broken(tmp_path))
    recorder.see(look(0), [said(0, "kaputt")])
    with pytest.raises(TypeError):
        recorder.see(look(60), [said(60)])
    recorder.see(look(120))
    assert saved == [(said(60),)]


def test_a_mark_that_waits_over_midnight_keeps_its_time(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    recorder = Recorder(history)
    midnight = 14 * 3600
    recorder.see(look(midnight - 1), (), [mark(midnight - 1)])
    recorder.see(look(midnight + 1), (), [mark(midnight + 1, person=None)])
    recorder.see(look(midnight + 2), (), [mark(midnight + 2, person="p2")])
    recorder.flush()
    whole = Period(BEGIN, BEGIN + 2 * midnight * SECOND)
    assert history.marks(PROJECT, whole) == [mark(midnight - 1)]


def test_a_damaged_file_is_set_aside(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    (tmp_path / NAME).write_bytes(b"Das ist keine Datenbank. " * 100)
    history = HistoryFile(tmp_path)
    with pytest.raises(HistoryError, match="lässt sich nicht lesen"):
        history.rounds(PROJECT)
    with caplog.at_level(logging.WARNING), pytest.raises(HistoryError, match="nicht schreiben"):
        history.keep(Round(PROJECT, 3, BEGIN, BEGIN, None))
    assert "war beschädigt" in caplog.text
    assert (tmp_path / "verlauf.defekt.db").read_bytes().startswith(b"Das ist keine")
    history.keep(Round(PROJECT, 3, BEGIN, BEGIN, None))
    assert len(history.rounds(PROJECT)) == 1


def test_without_a_folder_nothing_can_be_written(tmp_path: Path) -> None:
    (tmp_path / "belegt").write_text("", encoding="utf-8")
    with pytest.raises(HistoryError, match="lässt sich nicht schreiben"):
        HistoryFile(tmp_path / "belegt").keep(Round(PROJECT, 3, BEGIN, BEGIN, None))


def test_reading_while_the_office_writes(tmp_path: Path) -> None:
    history = HistoryFile(tmp_path)
    history.keep(Round(PROJECT, 3, BEGIN, BEGIN, None))
    with closing(sqlite3.connect(tmp_path / NAME)) as office, office:
        office.execute("DELETE FROM round")  # Noch nicht abgeschlossen.
        assert len(history.rounds(PROJECT)) == 1
