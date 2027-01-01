"""Bei jedem Meeting die Zahlen der Runde ablegen: genau einmal, auch nach einem Neustart."""

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.shared.language import Language
from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.as_json import rounds_as_json
from officorama.verlauf.application.markdown import rounds_as_markdown
from officorama.verlauf.application.rounds import RoundKeeper
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.report import Report
from tests.claude import PROJECT
from tests.unit.history import BUSY, QUIET, Morning


class Meetings:
    def __init__(self, folder: Path) -> None:
        folder.mkdir()
        self.history = HistoryFile(folder)
        morning = Morning(folder)
        self.examine: Callable[[str, Period], Report] = morning.examiner().report
        self.waiting: list[Callable[[], None]] = []
        self.opens()

    def opens(self) -> None:
        """Das Büro startet neu und weiß nur noch, was in der Datei steht."""
        self.keeper = RoundKeeper(
            self.history,
            lambda project, period: self.examine(project, period),
            self.waiting.append,
        )

    def finish(self) -> int:
        """Lässt laufen, was nebenher wartet, und sagt, wie viel das war."""
        waiting, self.waiting[:] = tuple(self.waiting), []
        for action in waiting:
            action()
        return len(waiting)

    def kept(self) -> list[tuple[int, datetime, datetime, bool]]:
        return [
            (each.number, each.begin, each.end, each.numbers is not None)
            for each in self.history.rounds(PROJECT)
        ]


@pytest.fixture
def meetings(tmp_path: Path) -> Meetings:
    return Meetings(tmp_path / "Officorama")


def test_each_round_goes_from_one_meeting_to_the_next(meetings: Meetings) -> None:
    for number, at in ((3, QUIET.begin), (4, QUIET.end), (4, QUIET.end), (5, BUSY.end)):
        meetings.keeper.see(PROJECT, number, at)
        meetings.finish()
    assert meetings.kept() == [
        (3, QUIET.begin, QUIET.begin, False),
        (4, QUIET.begin, QUIET.end, True),
        (5, BUSY.begin, BUSY.end, True),
    ]
    rounds = meetings.history.rounds(PROJECT)
    assert rounds[2].numbers
    assert json.loads(rounds[2].numbers)["zahlen"]["aufrufe"]["wert"] == 23
    table = rounds_as_markdown(rounds, Language.GERMAN).splitlines()
    [calls] = [row for row in table if row.startswith("| Aufrufe von Werkzeugen")]
    assert "| 5" in calls
    assert "| 23" in calls
    assert [each["runde"] for each in json.loads(rounds_as_json(rounds, Language.GERMAN))] == [4, 5]


def test_after_a_restart_no_round_is_counted_twice(meetings: Meetings) -> None:
    meetings.keeper.see(PROJECT, 3, QUIET.begin)
    meetings.keeper.see(PROJECT, 4, QUIET.end)
    meetings.opens()  # Geschlossen, während die Zahlen noch gezählt wurden.
    meetings.keeper.see(PROJECT, 4, BUSY.end)
    assert meetings.finish() == 2
    assert meetings.kept()[1:] == [(4, QUIET.begin, QUIET.end, True)]
    meetings.opens()
    meetings.keeper.see(PROJECT, 4, BUSY.end + timedelta(hours=1))
    assert meetings.finish() == 0


def test_an_older_number_or_a_clock_set_back_is_no_new_round(meetings: Meetings) -> None:
    meetings.keeper.see(PROJECT, 3, QUIET.end)
    meetings.keeper.see(PROJECT, 2, BUSY.end)
    meetings.keeper.see(PROJECT, 4, QUIET.begin)
    assert meetings.finish() == 0


def test_when_counting_fails_the_next_start_tries_again(
    meetings: Meetings, caplog: pytest.LogCaptureFixture
) -> None:
    meetings.keeper.see(PROJECT, 3, QUIET.begin)
    examine = meetings.examine

    def fail(_project: str, _period: Period) -> Report:
        raise MemoryError

    meetings.examine = fail
    with caplog.at_level(logging.ERROR):
        meetings.keeper.see(PROJECT, 4, QUIET.end)
        meetings.finish()
    assert "Runde 4 ließen sich nicht ablegen" in caplog.text
    assert len(meetings.kept()) == 1
    meetings.examine = examine
    meetings.opens()
    meetings.keeper.see(PROJECT, 4, BUSY.end)
    meetings.finish()
    assert meetings.kept()[1:] == [(4, QUIET.begin, BUSY.end, True)]


def test_without_a_meeting_there_is_nothing_to_show(meetings: Meetings) -> None:
    assert "Noch keine Runde" in rounds_as_markdown(
        meetings.history.rounds(PROJECT), Language.GERMAN
    )
    assert json.loads(rounds_as_json([], Language.GERMAN)) == []


def test_a_number_that_did_not_exist_back_then_is_a_gap(meetings: Meetings) -> None:
    for number, at in ((3, QUIET.begin), (4, QUIET.end), (5, BUSY.end)):
        meetings.keeper.see(PROJECT, number, at)
        meetings.finish()
    [_, old, new] = meetings.history.rounds(PROJECT)
    numbers = json.loads(old.numbers or "")
    del numbers["zahlen"]["commits"]
    table = rounds_as_markdown([replace(old, numbers=json.dumps(numbers)), new], Language.GERMAN)
    assert "| Commits | – | 5 (21,7) |" in table


def test_a_round_is_kept_in_german_and_read_in_either_language(meetings: Meetings) -> None:
    """Was beim Ablegen noch anders gezählt wurde, behält seine Worte."""
    for number, at in ((3, QUIET.begin), (4, QUIET.end)):
        meetings.keeper.see(PROJECT, number, at)
        meetings.finish()
    kept = meetings.history.rounds(PROJECT)[1]
    numbers = json.loads(kept.numbers or "")
    assert numbers["zahlen"]["aufrufe"]["titel"] == "Aufrufe von Werkzeugen"
    numbers["zahlen"]["commits"]["titel"] = "Eingecheckt"
    numbers["zahlen"]["frueher"] = numbers["zahlen"]["commits"] | {"titel": "Gibt es nicht mehr"}
    rounds = [replace(kept, numbers=json.dumps(numbers))]
    text = rounds_as_markdown(rounds, Language.ENGLISH)
    assert text.startswith("# Numbers per round\n\nIn brackets per 100 calls.\n")
    until = QUIET.end.astimezone()
    assert f"| Number | Round 4, until {until:%d} Dec 2026, {until:%H:%M} |" in text
    for title in ("Tool calls", "Eingecheckt", "Gibt es nicht mehr"):
        assert f"| {title} |" in text
    [found] = json.loads(rounds_as_json(rounds, Language.ENGLISH))
    calls = found["zahlen"]["aufrufe"]
    assert (calls["titel"], calls["aufgeteilt_nach"], calls["einheit"]) == (
        "Tool calls",
        "Session",
        "Anzahl",
    )
    assert calls["gezaehlt"] == "Each call once, when it began, including those of helpers."
    assert json.loads(rounds_as_json(rounds, Language.GERMAN)) == [{"runde": 4, **numbers}]
