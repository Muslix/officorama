"""Wer in einem alten Branch startet, liest gleich im Einstieg, dass sie erst aufholen soll: Der
kommt beim Start, lange bevor eine Runde des Büros sie sieht (docs/adr/0066)."""

import time
from collections.abc import Callable, Generator, Sequence
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

from officorama.board.adapters import mcp_call
from officorama.board.adapters.access_files import AccessFiles
from officorama.board.adapters.board_file import BoardFile
from officorama.board.adapters.step_file import StepFiles
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.own_files import PeopleFile, PlacesFile
from officorama.buero.adapters.session_starts import SessionStarts
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.staff import Staff
from officorama.buero.domain.readings import Condition
from officorama.sitzungen.application.running import Running
from officorama.sitzungen.domain.earlier import EarlierSession
from officorama.steuerung.application.launching import Launcher
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.models import PRESET
from tests.unit.main_branch import HOME, FakeGit
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.terminals import FakeOrders, FakeTerminals
from tests.unit.test_app import running
from tests.unit.test_starting import FakeShelf

CRANE = f"{HOME}\\.claude\\worktrees\\kran"
OLD = "p-alt"


class ReadingTerminals(FakeTerminals):
    """Jede Sitzung liest ihren Einstieg, sobald ihr Fenster aufgeht, wie der Hook."""

    def __init__(self, own: Path) -> None:
        super().__init__()
        self.own = own
        self.coming = OLD
        self.read: list[str] = []

    @override
    def open(self, arguments: Sequence[str]) -> None:
        super().open(arguments)
        self.read.append(mcp_call.desk_of(str(self.own), "hafen", self.coming).unasked())


class Pc:
    def __init__(self, own: Path) -> None:
        self.git, self.world = FakeGit(), FakeWorld()
        self.git.branch("kran", "kran.gd")
        self.git.places["kran"] = "kran"
        self.terminals, self.notes = ReadingTerminals(own), StepFiles(own)
        board = Board(BoardFile(own), lambda: NOON)
        steering = Steering(FakeMailboxes(), FakeEnclosures(), lambda: NOON, lambda: "k")
        names = iter((OLD, "p-neu"))
        staff = Staff(PeopleFile(own), PlacesFile(own), lambda: NOON, names.__next__)
        assert staff.expect("s-1", "hafen", "Spiel", "Spiel") == OLD
        staff.expect_no_more(OLD)  # Das ist lange her.
        starts = SessionStarts(
            Launcher(steering, self.terminals, FakeOrders(), Running, lambda: NOON),
            lambda _: [EarlierSession("s-1", CRANE, NOON, title="Kran")],
            staff,
            Folders(look=lambda _: True),
            AccessFiles(own, "python"),
            lambda: "s-neu",
            lambda _, __: nullcontext(()),
            FakeShelf(),
            lambda: None,
            does=lambda _, __: "",
            pass_on=board.pass_on,
        )
        self.card = board.create(
            "hafen", Draft(Texts("Kran"), Column.NEXT, meant_for=Meant("Spiel")), USER
        )
        board.take("hafen", self.card, Actor(OLD, "Spiel", "Spiel"))
        self.is_there(Condition.WORKING)
        self.lands(40)
        sources = replace(self.world.sources(), git=self.git, steps=self.notes, starts=starts)
        self.building = Building(sources, lambda: NOON, Pace(publish=0.01, dispatch=0.01))

    def is_there(self, condition: Condition) -> None:
        self.old = person(OLD, role="Spiel", condition=condition, folder=CRANE, sessions=("s-1",))
        self.world.people.answer = (self.old,)

    def lands(self, commits: int) -> None:
        for number in range(commits):
            self.git.lands(f"Nr. {number}", "a")
        self.world.checkouts.answer = {"hafen": self.git.checkout()}

    def behind(self) -> int | None:
        step = self.notes.of(OLD)
        return step.behind if step else None


@pytest.fixture
def pc(tmp_path: Path) -> Generator[Pc]:
    pc = Pc(tmp_path)
    with running(pc.building):
        until(lambda: pc.behind() == 40)
        yield pc


def until(seen: Callable[[], object]) -> None:
    end = time.monotonic() + 10
    while not seen():
        assert time.monotonic() < end
        time.sleep(0.01)


def leaves(pc: Pc) -> None:
    """Sie geht, und der Hauptbranch geht ohne sie weiter."""
    pc.is_there(Condition.AWAY)
    until(lambda: pc.building.state().offices[0].members[0].person.condition is Condition.AWAY)
    pc.lands(5)
    trailing = pc.building.trailing
    assert trailing
    until(lambda: (drift := trailing.drift("hafen")) and drift.main.commit.startswith("m45"))


def reads_the_step_first(pc: Pc) -> None:
    [entry] = pc.terminals.read
    step = "Dein erster Schritt, noch vor der Karte: Der Branch `kran` liegt 45 Commits hinter"
    assert step in entry
    assert entry.index(step) < entry.index(f"Deine Karte {pc.card}: Kran")


def test_who_is_resumed_in_an_old_branch_reads_the_first_step(pc: Pc) -> None:
    leaves(pc)
    pc.building.starting.resume(OLD)
    reads_the_step_first(pc)


def test_who_relieves_someone_in_an_old_branch_reads_it_too(pc: Pc) -> None:
    leaves(pc)
    pc.terminals.coming = "p-neu"
    pc.building.starting.relieve(pc.old, "Spiel", CRANE, PRESET, nullcontext())
    reads_the_step_first(pc)
