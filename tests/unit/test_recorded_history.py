"""Was aus dem laufenden Büro in den Verlauf kommt."""

from dataclasses import replace
from datetime import datetime

import pytest

from officorama.buero.adapters.recorded_history import RecordedHistory
from officorama.buero.domain.events import Arrival, MeetingBegins, Message
from officorama.buero.domain.readings import Load, Machine, NamedLoad, Program, Usage
from officorama.buero.domain.state import Readings, SourceStatus, State, assemble
from officorama.buero.ports.sources import SourceError
from officorama.team.domain.team import Review, Team
from officorama.verlauf.domain import recording
from officorama.verlauf.domain.recording import (
    MACHINE,
    WHOLE,
    HistoryError,
    LoadRow,
    Look,
    Mark,
    MarkKind,
    Said,
)
from tests.unit.language import german
from tests.unit.offices import NOON, FakeWorld, person


class FakeRecorder:
    def __init__(self) -> None:
        self.looks: list[Look] = []
        self.said: list[Said] = []
        self.marks: list[Mark] = []
        self.flushed = 0
        self.failure = False

    def see(self, look: Look, messages: list[Said], marks: tuple[Mark, ...]) -> None:
        if self.failure:
            raise HistoryError("verlauf.db lässt sich nicht schreiben")
        self.looks.append(look)
        self.said += messages
        self.marks += marks

    def flush(self) -> None:
        if self.failure:
            raise HistoryError("verlauf.db lässt sich nicht schreiben")
        self.flushed += 1


class FakeRounds:
    def __init__(self) -> None:
        self.seen: list[tuple[str, int, datetime]] = []

    def see(self, project: str, number: int, at: datetime) -> None:
        self.seen.append((project, number, at))


class Desk:
    def __init__(self) -> None:
        self.recorder = FakeRecorder()
        self.rounds = FakeRounds()
        self.history = RecordedHistory(self.recorder, self.rounds)  # pyright: ignore[reportArgumentType]


@pytest.fixture
def desk() -> Desk:
    return Desk()


def state(
    usage: Usage | None = None, hint: str | None = None, compactions: int = 0, **teams: Team
) -> State:
    world = FakeWorld()
    readings = Readings(
        offices=world.offices.read().value,
        people=(person("p1", compactions=compactions), person("p2")),
        usage=usage or Usage(),
        teams=teams,
        spending=world.spending.read().value,
        limits=None,
        alerts=(),
        checkouts=world.checkouts.read().value,
    )
    return assemble(NOON, readings, (SourceStatus("Last", hint),))


USAGE = Usage(
    Machine(50, 900, 32000, 7, 100, 12000),
    (
        NamedLoad("Session p1", Load(20, 300, 5, 80, (Program("Godot", 1, 15, 200, 5),)), "p1"),
        NamedLoad("Übriges", Load(30, 600, 2, 20)),
    ),
)


def test_people_and_loads(desk: Desk) -> None:
    desk.history.see(state(USAGE), [], german)
    [look] = desk.recorder.looks
    assert look.at == NOON
    folder = "D:\\Hafen"
    assert look.people == (
        recording.Present("p1", folder, "Session p1", "arbeitet"),
        recording.Present("p2", folder, "Session p2", "arbeitet"),
    )
    assert look.loads == (
        LoadRow("p1", WHOLE, recording.Load(20, 300, 5, 80)),
        LoadRow("p1", "Godot", recording.Load(15, 200, 5)),
        LoadRow("Übriges", WHOLE, recording.Load(30, 600, 2, 20)),
        LoadRow(MACHINE, WHOLE, recording.Load(50, 900, 7, 100)),
    )


def test_an_old_measurement_is_not_counted_again(desk: Desk) -> None:
    desk.history.see(state(USAGE, hint="antwortet nicht"), [], german)
    desk.history.see(state(), [], german)
    assert [look.loads for look in desk.recorder.looks] == [(), ()]


def test_messages_of_a_known_office(desk: Desk) -> None:
    message = Message("hafen", NOON, "p1", "p2", "Fertig")
    others = [replace(message, office="weg"), Arrival("hafen", NOON, "p2")]
    desk.history.see(state(), [message, *others], german)
    assert desk.recorder.said == [Said(NOON, "D:\\Hafen", "p1", "p2", "Fertig")]


def test_marks_of_the_state_and_its_events(desk: Desk) -> None:
    desk.history.see(state(), [MeetingBegins("hafen", NOON)], german)
    [meeting] = desk.recorder.marks
    assert (meeting.kind, meeting.project) == (MarkKind.MEETING, "D:\\Hafen")


def test_a_compaction_is_noticed_when_the_count_goes_up_by_one(desk: Desk) -> None:
    # Beim ersten Blick und nach einem Sprung weiß niemand, wann es geschah.
    for count in (3, 3, 4, 4, 7, 0, 1):
        desk.history.see(state(compactions=count), [], german)
    assert [(mark.kind, mark.person, mark.text) for mark in desk.recorder.marks] == [
        (MarkKind.COMPACTION, "p1", "4"),
        (MarkKind.COMPACTION, "p1", "1"),
    ]


def test_the_round_in_the_review(desk: Desk) -> None:
    review = Review(4, "28.12.2026", "", (), NOON)
    desk.history.see(state(hafen=Team()), [], german)
    desk.history.see(state(), [], german)
    desk.history.see(state(hafen=Team(review=review)), [], german)
    assert desk.rounds.seen == [("D:\\Hafen", 4, NOON)]


def test_what_cannot_be_written_is_a_source_that_fails(desk: Desk) -> None:
    desk.history.flush()
    desk.history.close()
    assert desk.recorder.flushed == 2
    desk.recorder.failure = True
    with pytest.raises(SourceError, match="lässt sich nicht schreiben"):
        desk.history.see(state(), [], german)
    with pytest.raises(SourceError, match="lässt sich nicht schreiben"):
        desk.history.close()
