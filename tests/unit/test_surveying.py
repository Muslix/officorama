"""Das Büro legt den Werkzeugen hin, wer gerade welche Dateien ändert (docs/adr/0091)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from officorama.board.adapters.work_file import VALID, WorkFiles
from officorama.board.domain.same_files import NO_WORK, Ground, Work
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.surveying import AGAIN, Surveying
from officorama.buero.domain.readings import Checkout, Office
from officorama.buero.domain.state import Readings
from officorama.git.domain.repository import Repository, Strand, Touched, Worktree
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.test_app import running
from tests.unit.test_board_web import until

HOME, CRANE, LAMP = "D:\\Hafen", "game/hafen/kran.gd", "game/licht/lampe.gd"
LOOSE = f"{HOME}\\.claude\\worktrees\\lose"
OFFICE = Office("hafen", "Hafen", HOME, shared_files=("*.csv",))


def git(*files: str) -> Checkout:
    """`files` liegen offen in einem Worktree ohne Branch, dazu kommt ein Branch ohne Ordner."""
    touched = (
        Touched(Strand("kran"), frozenset({CRANE, "texte.csv"})),
        Touched(Strand(None, LOOSE), uncommitted=frozenset(files)),
    )
    places = (Worktree(HOME, main=True), Worktree(LOOSE))
    return Checkout(Repository(NOON, places, (), touched=touched))


class Notes:
    def __init__(self) -> None:
        self.noted: list[Work] = []
        self.broken = False

    def note(self, office: str, work: Work) -> None:
        assert office == OFFICE.id
        if self.broken:
            raise OSError
        self.noted.append(work)


def test_it_writes_again_only_if_something_changed_or_time_went_by() -> None:
    notes, now = Notes(), [NOON]
    readings = [Readings(offices=(OFFICE,), people=(person("a", folder=LOOSE),))]
    surveying = Surveying(lambda: readings[0], notes, lambda: now[0])
    surveying.look()
    assert notes.noted == []  # Git hat noch nicht geantwortet.
    readings[0] = replace(readings[0], checkouts={"hafen": git(LAMP)})
    for _ in range(2):
        surveying.look()
    ids = frozenset({"a"})
    open_there = frozenset({LAMP})
    loose = Ground(open_there, None, "lose", ids, open_there, ids)
    assert notes.noted == [Work((Ground(frozenset({CRANE}), "kran"), loose), ("*.csv",))]
    now[0] += AGAIN
    surveying.look()
    assert len(notes.noted) == 2
    readings[0] = replace(readings[0], checkouts={"hafen": None})
    notes.broken = True
    surveying.look()
    notes.broken = False
    surveying.look()
    assert notes.noted[2:] == [Work(rules=("*.csv",))]
    assert VALID > AGAIN


def test_the_tool_reads_what_the_office_wrote(tmp_path: Path) -> None:
    def files(now: Callable[[], datetime] = lambda: NOON) -> WorkFiles:
        return WorkFiles(tmp_path, now)

    assert files().of("hafen") == NO_WORK
    world = FakeWorld()
    world.offices.answer = (OFFICE,)
    world.people.answer = (person("a", folder=LOOSE),)
    world.checkouts.answer = {"hafen": git(LAMP)}
    sources = replace(world.sources(), work=files())
    with running(Building(sources, lambda: NOON, Pace(publish=0.01, dispatch=0.01))):
        until(lambda: files().of("hafen") != NO_WORK)
    found = files().of("hafen")
    assert [(each.branch, each.worktree, each.files) for each in found.grounds] == [
        ("kran", None, {CRANE}),
        (None, "lose", {LAMP}),
    ]
    assert found.grounds[1].present == found.grounds[1].people == {"a"}
    later = files(lambda: NOON + VALID + timedelta(seconds=1))
    assert later.of("hafen") == Work(rules=("*.csv",))
