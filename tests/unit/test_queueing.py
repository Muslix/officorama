"""Die Merge-Schlange: wer dran ist, was zurückgeht und was sie anhält (Spec 3.4, ADR 0065).

Board und Einstellungen sind die echten Regeln. Was Git sagt, legt der Test hin; mit echtem Git
steht es in `test_queue_web.py`."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import THE_OFFICE, USER, Actor, Meant
from officorama.board.domain.card import Column, Priority
from officorama.board.domain.history import What
from officorama.board.domain.refusals import BoardError
from officorama.buero.application.branching import Branching
from officorama.buero.application.joining import Joining, NotReadyError
from officorama.buero.application.queueing import PAUSE, Queueing
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.merging import OfficeMerging, Stop
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.queue import Queue
from officorama.buero.domain.readings import Checkout, Condition, Office, Pause, Person
from officorama.buero.domain.state import Readings
from officorama.buero.ports.merging import Merger
from officorama.git.application.merging import Course
from officorama.git.domain.branches import BranchState, Overview, RepositoryError
from officorama.git.domain.merging import Failure, Landing, Merged, MergeError, Stage, Wanted
from officorama.git.domain.repository import Branch, Commit, Repository
from officorama.shared.language import Language, sentence
from officorama.team.domain.team import Job, Team
from tests.unit.boards import EXAMINER, GAME, Desk, moved_out
from tests.unit.language import german, said
from tests.unit.offices import NOON, person

LONG_AGO = NOON - timedelta(days=3)


@dataclass
class Pier:
    """Ein Büro mit Board und Branches. Was beim Zusammenführen herauskommt, sagt `fails`."""

    desk: Desk
    office: Office
    branches: dict[str, BranchState] = field(default_factory=dict[str, BranchState])
    fails: dict[int, MergeError] = field(default_factory=dict[int, MergeError])
    merged: list[int] = field(default_factory=list[int])
    good: dict[str, bool | None] = field(default_factory=dict[str, bool | None])
    """Ob das „gut“ zu einem Branch noch gilt."""
    broken: str = ""
    """Git ist hier nicht zu lesen."""

    def checked(self, priority: Priority = Priority.NORMAL) -> int:
        number = self.desk.in_column(Column.DONE)
        self.desk.board.prioritise(self.office.id, number, priority, USER)
        self.branch(number)
        return number

    def branch(self, number: int, name: str = "kran", **values: Any) -> str:
        branch = f"karte-{number}-{name}"
        last = Commit(f"{number:040}", LONG_AGO, "Kran")
        known: dict[str, Any] = {"unpushed": 0, "ahead": 1}
        self.branches[branch] = BranchState(Branch(branch, last.id), last, **known | values)
        return branch

    def again(self, number: int, last: Column = Column.CHECKING, by: Actor | None = GAME) -> None:
        for step in (Column.RUNNING, Column.CHECKING, Column.DONE):
            who = USER if step is Column.DONE or by is None else by
            self.desk.board.move(self.office.id, number, step, who)
            if step is last:
                return


class Port(Merger):
    """Alle Büros, und was zwischen ihnen geteilt ist."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.now = NOON
        self.piers: dict[str, Pier] = {}
        self.people: tuple[Person, ...] = ()
        self.teams: dict[str, Team] = {}
        self.stale = False
        """Die Liste der Büros zeigt noch, was vorher galt."""
        self.full = False
        """Einstellungen lassen sich nicht speichern."""
        self.go = Event()
        self.go.set()
        self.at_work: list[tuple[str, int]] = []
        self.most_at_once: dict[str, int] = {}
        self.wanted: list[Wanted] = []
        self.looks = 0
        self.resting: Callable[[], object] = lambda: None
        """Geschieht, sobald ein Zusammenführen begonnen hat."""
        self.opens("hafen")
        self.restart()

    def opens(self, office: str) -> Pier:
        place = Office(office, "Hafen", f"D:\\{office}", merging=OfficeMerging("make", alone=True))
        pier = Pier(Desk(self.folder, office), place)
        self.piers[office] = pier
        return pier

    @property
    def pier(self) -> Pier:
        return self.piers["hafen"]

    def restart(self) -> None:
        branching = Branching(self, self.readings, self.clock, lambda: None)  # pyright: ignore[reportArgumentType]
        board = self.pier.desk.board
        self.joining = Joining(
            self, board, branching, None, self.readings, self.clock, lambda: None
        )
        self.queueing = Queueing(
            self.joining,
            board.landing,
            self,  # pyright: ignore[reportArgumentType]
            self.readings,
            self.clock,
            lambda: None,
        )

    def clock(self) -> datetime:
        return self.now

    def readings(self) -> Readings:
        offices = tuple(each.office for each in self.piers.values())
        return Readings(
            offices=self.shown_offices if self.stale else offices,
            people=self.people,
            teams=self.teams,
            boards=Counting(BoardFile(self.folder)).tallies(),
            checkouts={
                office: Checkout(Repository(self.now, sign=repr(each.branches)))
                for office, each in self.piers.items()
            },
        )

    # Einstellungen

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        if office not in self.piers:
            raise UnknownOfficeError
        after = change(self.piers[office].office)
        if self.full:
            raise PermissionError
        self.shown_offices = tuple(each.office for each in self.piers.values())
        self.piers[office].office = after

    # Git

    def overview(self, office: Office, count: int) -> Overview:
        self.looks += 1
        pier = self.piers[office.id]
        if pier.broken:
            raise RepositoryError(pier.broken)
        first = Commit("0" * 40, LONG_AGO, "Hafen")
        main = BranchState(Branch("main", first.id), first, unpushed=0)
        return Overview(main, tuple(pier.branches.values()))

    def still_checked(self, office: Office, branch: str, approved: datetime) -> bool | None:
        return self.piers[office.id].good.get(branch)

    def merge(
        self,
        office: Office,
        wanted: Wanted,
        course: Course,
        landed: Callable[[Landing], None],
        free: Callable[[], bool],
    ) -> Merged:
        pier, number = self.piers[office.id], int(wanted.ticket)
        self.wanted.append(wanted)
        self.at_work.append((office.id, number))
        here = sum(each == office.id for each, _ in self.at_work)
        self.most_at_once[office.id] = max(here, self.most_at_once.get(office.id, 0))
        try:
            self.resting()
            course.enter(Stage.CHECKING)
            assert self.go.wait(20)
            course.enter(Stage.CHECKING)  # Wirft, wenn jemand abgebrochen hat.
            if error := pier.fails.get(number):
                raise error
            if not course.still():
                raise MergeError(Failure.OBSTACLE, sentence("merge.not_approved", number="1"))
            course.enter(Stage.PUSHING)
            landing = Landing(wanted.ticket, wanted.branch, f"m{number}", "main")
            landed(landing)
            pier.merged.append(number)
            pier.branches.pop(wanted.branch)
            self.now += timedelta(minutes=4)
            return Merged(landing, already=False, behind=None)
        finally:
            self.at_work.remove((office.id, number))

    def resume(self, office: Office, landed: Callable[[Landing], None]) -> None: ...

    # Runden

    def round(self) -> None:
        asyncio.run(self.queueing.tend())

    def settled(self) -> None:
        end = time.monotonic() + 20
        while self.joining.all_running():
            assert time.monotonic() < end
            time.sleep(0.002)

    def tend(self, times: int = 1) -> None:
        for _ in range(times):
            self.round()
            self.settled()
            self.now += timedelta(seconds=11)

    @property
    def queue(self) -> Queue:
        return self.queueing.shown()["hafen"]

    @property
    def waiting(self) -> dict[int, str | None]:
        return {
            each.number: said(each.missing) if each.missing else None for each in self.queue.waiting
        }


@pytest.fixture
def port(tmp_path: Path) -> Port:
    return Port(tmp_path)


def conflict() -> MergeError:
    why = sentence("merge.conflict")
    commits = ("abc1234 Kai verbreitert",)
    return MergeError(Failure.CONFLICT, why, ("kai.gd", "kran.gd"), commits=commits)


def red(output: str = "Szene kaputt") -> MergeError:
    return MergeError(Failure.RED, sentence("merge.check_red", code="1"), output=output)


def main_red() -> MergeError:
    return MergeError(Failure.MAIN_RED, sentence("merge.main_red"), output="war schon so")


def last_words(pier: Pier, number: int) -> tuple[What, str]:
    entry = pier.desk.detail(number).entries[-1]
    return entry.what, entry.text


# Reihenfolge


def test_one_after_the_other_by_priority_then_age(port: Port) -> None:
    pier = port.pier
    low, first, second = pier.checked(Priority.LOW), pier.checked(), pier.checked()
    urgent = pier.checked(Priority.URGENT)
    pier.desk.in_column(Column.DONE)  # Fertig ohne Branch: Hier ist nichts zu tun.
    port.tend(times=6)
    assert pier.merged == [urgent, first, second, low]
    assert port.most_at_once == {"hafen": 1}
    entry = pier.desk.detail(first).entries[-1]
    assert (entry.what, entry.who, entry.text) == (What.MERGED, THE_OFFICE, f"m{first}")
    assert port.queue == Queue(on=True, lasted=240)
    assert all(each.blames and each.check == "make" for each in port.wanted)


def test_it_shows_what_runs_and_what_waits(port: Port) -> None:
    pier = port.pier
    first, second = pier.checked(), pier.checked()
    port.go.clear()
    port.round()
    port.round()  # Solange eines läuft, beginnt kein zweites.
    running = port.queue.running
    assert running
    assert (running.number, running.branch, running.since) == (first, f"karte-{first}-kran", NOON)
    assert (running.title, running.alone) == ("Kran", True)
    assert port.waiting == {second: None}
    port.go.set()
    port.settled()
    assert pier.merged == [first]


def test_what_just_ended_no_longer_waits(port: Port) -> None:
    """Schon vor der nächsten Runde."""
    pier = port.pier
    merged, clashing, stuck = pier.checked(), pier.checked(), pier.checked()
    pier.fails[clashing] = conflict()
    pier.fails[stuck] = MergeError(Failure.TROUBLE, sentence("merge.no_place"))
    for left in ([clashing, stuck], [stuck], [stuck]):
        port.round()
        port.settled()
        assert list(port.waiting) == left
        port.now += timedelta(seconds=11)
    assert (pier.merged, port.waiting[stuck]) == (
        [merged],
        "Das Büro kann in seinem eigenen Ordner nicht schreiben.",
    )


def test_switched_off_nothing_happens(port: Port) -> None:
    pier = port.pier
    pier.checked()
    pier.office = replace(pier.office, merging=OfficeMerging("make"))
    port.tend(times=2)
    assert (pier.merged, port.queueing.shown(), port.looks) == ([], {}, 0)


def test_a_card_an_older_version_laid_aside_does_not_queue(port: Port) -> None:
    pier = port.pier
    pier.checked()
    board = pier.desk.board
    board.hand_over("hafen", None, "Der Greifer hält.", Actor("p-1", "Kran", "Grafik"))
    moved_out(port.folder)
    port.tend(times=2)
    assert (pier.merged, port.waiting) == ([], {})


def test_what_is_missing_holds_nobody_else_up(port: Port) -> None:
    pier = port.pier
    first, second, third = pier.checked(), pier.checked(), pier.checked()
    pier.branch(first, unpushed=2)
    pier.branch(second, "anders")
    port.tend(times=2)
    assert pier.merged == [third]
    assert port.waiting == {
        first: f"karte-{first}-kran ist nicht gepusht, oder bei origin steht etwas anderes.",
        second: f"Zu dieser Karte gehören mehrere Branches: karte-{second}-kran,"
        f" karte-{second}-anders. Welcher gilt, weiß das Büro nicht.",
    }


def test_two_offices_at_once_do_not_wait_for_each_other(port: Port) -> None:
    other = port.opens("werft")
    numbers = [each.checked() for each in (port.pier, other) for _ in range(2)]
    port.go.clear()
    port.round()
    assert sorted(port.joining.all_running()) == ["hafen", "werft"]
    port.go.set()
    port.settled()
    port.tend(times=2)
    assert port.pier.merged + other.merged == numbers
    assert port.most_at_once == {"hafen": 1, "werft": 1}


def test_trouble_in_one_office_does_not_stop_the_others(
    port: Port, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = port.opens("werft")
    port.pier.checked()
    number = other.checked()
    look = port.pier.desk.board.landing.look

    def locked(office: str) -> object:
        if office == "hafen":
            raise BoardError(sentence("board.locked"))
        return look(office)

    monkeypatch.setattr(port.pier.desk.board.landing, "look", locked)
    with pytest.raises(BoardError):
        port.round()
    port.settled()
    assert other.merged == [number]


def test_at_rest_it_does_not_ask_git_again(port: Port) -> None:
    port.pier.branch(port.pier.checked(), unpushed=2)
    port.tend(times=5)
    assert port.looks == 1
    port.now += timedelta(minutes=5)
    port.tend()
    assert port.looks == 2


# Zurück an den, der gebaut hat


def test_a_conflict_goes_back_with_files_and_commits(port: Port) -> None:
    pier = port.pier
    number, other = pier.checked(), pier.checked()
    pier.fails[number] = conflict()
    port.tend(times=3)
    card = pier.desk.card(number)
    assert (card.column, card.meant_for) == (Column.NEXT, Meant("Spiel"))
    what, text = last_words(pier, number)
    assert what is What.BOUNCED
    assert text == (
        f"Der Branch karte-{number}-kran ließ sich nicht zusammenführen: Er stößt mit main"
        " zusammen. Hol main herein und löse den Konflikt.\n\n"
        "Diese Dateien:\n- kai.gd\n- kran.gd\n\n"
        "Das kam dort auf main dazu:\n- abc1234 Kai verbreitert"
    )
    assert pier.merged == [other], "die nächste wartet nicht darauf"


def test_what_the_examiner_built_goes_back_to_the_lead(port: Port) -> None:
    pier = port.pier
    number = pier.desk.add(meant_for=None)
    pier.branch(number)
    pier.again(number, by=EXAMINER)
    pier.desk.board.move("hafen", number, Column.DONE, USER)
    pier.fails[number] = conflict()
    port.tend()
    card = pier.desk.card(number)
    assert (card.column, card.meant_for) == (Column.NEXT, Meant("Leitung"))


def test_a_red_check_goes_back_with_the_end_of_the_output(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = red("Zeile\n" * 2000 + "Szene kaputt\n")
    port.tend()
    _, text = last_words(pier, number)
    assert "Mit main zusammen ist der Prüfbefehl rot, main allein ist grün." in text
    assert "Das Ende der Ausgabe:\nZeile\n" in text
    assert text.endswith("Szene kaputt")
    assert len(text) < 3_500


def test_a_check_that_says_nothing_and_takes_too_long(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = MergeError(Failure.SLOW, sentence("merge.check_slow", minutes=10))
    port.tend()
    _, text = last_words(pier, number)
    assert text.endswith("Hol main herein und behebe es.")


def test_many_files_and_one_long_line(port: Port) -> None:
    pier = port.pier
    first, second = pier.checked(), pier.checked()
    files = [f"{number}.gd" for number in range(23)]
    pier.fails[first] = MergeError(Failure.CONFLICT, sentence("merge.conflict"), files)
    pier.fails[second] = red("x" * 9_000)
    port.tend(times=2)
    _, text = last_words(pier, first)
    assert text.endswith("- 19.gd\n- und 3 weitere")
    assert "x" * 3_000 in last_words(pier, second)[1]


def test_in_an_english_office_it_speaks_english(port: Port) -> None:
    pier = port.pier
    pier.office = replace(pier.office, language=Language.ENGLISH)
    number = pier.checked()
    pier.fails[number] = conflict()
    port.tend()
    assert "Bring in main and resolve the conflict." in last_words(pier, number)[1]


def test_the_second_time_it_goes_to_the_lead_and_then_nothing_happens(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()
    port.tend()
    pier.again(number, Column.DONE)
    pier.fails[number] = red()
    port.tend()
    card = pier.desk.card(number)
    assert (card.column, card.meant_for) == (Column.NEXT, Meant("Leitung"))
    assert last_words(pier, number)[1].endswith("führt das Büro sie nicht mehr zusammen.")
    pier.again(number, Column.DONE, by=None)
    del pier.fails[number]
    port.now += timedelta(hours=1)
    port.tend(times=3)
    assert (pier.merged, len(port.wanted)) == ([], 2)
    assert port.waiting == {
        number: "Zweimal gescheitert: Diese führst nur noch du zusammen, an der Karte."
    }


def test_if_the_role_is_gone_the_lead_gets_it(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()
    port.teams["hafen"] = Team(jobs=(Job("Leitung", ""), Job("Grafik", "")))
    port.tend()
    assert pier.desk.card(number).meant_for == Meant("Leitung")


def test_a_role_the_project_names_nowhere_still_gets_it(port: Port) -> None:
    pier = port.pier
    signals = Actor("p-signal", "Signale", "Signaltechnik")
    number = pier.desk.add(meant_for=Meant("Signaltechnik"))
    pier.again(number, Column.DONE, by=signals)
    pier.branch(number)
    pier.fails[number] = conflict()
    port.tend()
    assert pier.desk.card(number).meant_for == Meant("Signaltechnik")


def test_who_has_no_role_is_replaced_by_whom_it_was_for(port: Port) -> None:
    pier = port.pier
    number = pier.desk.add(meant_for=Meant("Grafik"))
    for step in (Column.RUNNING, Column.CHECKING, Column.DONE):
        pier.desk.board.move("hafen", number, step, USER)
    pier.branch(number)
    pier.fails[number] = conflict()
    port.tend()
    assert pier.desk.card(number).meant_for == Meant("Grafik")


def test_nobody_is_known_who_built_it(port: Port) -> None:
    pier = port.pier
    number = pier.desk.add(meant_for=None)
    for step in (Column.RUNNING, Column.CHECKING, Column.DONE):
        pier.desk.board.move("hafen", number, step, USER)
    pier.branch(number)
    pier.fails[number] = conflict()
    port.tend()
    assert pier.desk.card(number).meant_for == Meant("Leitung")


def test_an_office_that_was_closed_meanwhile_gets_nothing_back(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()
    port.resting = lambda: port.piers.pop("hafen")
    port.round()
    port.settled()
    assert pier.desk.card(number).column is Column.DONE


# Ob das „gut“ noch gilt


def test_brought_back_with_only_the_main_branch_it_counts_as_checked(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()
    port.tend()
    pier.again(number)
    del pier.fails[number]
    pier.good[f"karte-{number}-kran"] = True
    port.tend(times=2)
    entries = pier.desk.detail(number).entries
    assert [each.what for each in entries[-3:]] == [What.SUBMITTED, What.APPROVED, What.MERGED]
    assert entries[-2].who == THE_OFFICE
    assert entries[-2].text.startswith("Das „gut“ von vorhin gilt weiter:")
    assert pier.merged == [number]


@pytest.mark.parametrize("good", [False, None])
def test_otherwise_somebody_checks_it_again(port: Port, good: bool | None) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()
    port.tend()
    pier.again(number)
    pier.good[f"karte-{number}-kran"] = good
    port.tend(times=2)
    assert pier.desk.card(number).column is Column.CHECKING


def test_not_pushed_or_unreadable_the_good_of_before_is_not_looked_at(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()
    port.tend()
    pier.again(number)
    branch = pier.branch(number, unpushed=1)
    pier.good[branch] = True
    port.tend()
    pier.branch(number)
    pier.broken = "kaputt"
    port.now += timedelta(minutes=5)
    port.tend()
    assert pier.desk.card(number).column is Column.CHECKING
    pier.broken = ""
    port.now += timedelta(minutes=5)
    port.tend()
    assert pier.merged == []
    assert pier.desk.card(number).column is Column.NEXT, "wieder zusammengestoßen"


def test_more_than_the_main_branch_came_in_after_the_good(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.good[f"karte-{number}-kran"] = False
    port.tend(times=2)
    assert (pier.merged, pier.desk.card(number).column) == ([], Column.CHECKING)
    what, text = last_words(pier, number)
    assert (what, text[:42]) == (
        What.CHECK_AGAIN,
        f"In karte-{number}-kran kam nach dem „gut“ noch et",
    )
    pier.desk.board.move("hafen", number, Column.DONE, USER)
    pier.good[f"karte-{number}-kran"] = True
    port.tend()
    assert pier.merged == [number]


def test_a_verdict_taken_back_while_it_runs_wins(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    port.resting = lambda: pier.desk.board.move(
        "hafen", number, Column.NEXT, USER, reason="Er kippt"
    )
    port.tend()
    assert pier.merged == []
    assert last_words(pier, number) == (What.REOPENED, "Er kippt")


# Was sie anhält


def test_a_board_that_cannot_be_read_just_then_lets_nothing_through(
    port: Port, monkeypatch: pytest.MonkeyPatch
) -> None:
    pier = port.pier
    number = pier.checked()

    def locked(*_: object) -> None:
        raise BoardError(sentence("merge.not_approved", number="1"))

    with monkeypatch.context() as patch:
        port.resting = lambda: patch.setattr(pier.desk.board, "card", locked)
        port.tend()
    assert (pier.merged, pier.desk.card(number).column) == ([], Column.DONE)


def test_a_verdict_taken_back_just_before_it_begins(
    port: Port, monkeypatch: pytest.MonkeyPatch
) -> None:
    pier = port.pier
    number, board = pier.checked(), pier.desk.board
    read = board.card

    def taken_back_afterwards(office: str, card: int) -> object:
        detail = read(office, card)
        if detail.card.column is Column.DONE:
            board.move(office, card, Column.NEXT, USER, reason="Doch nicht.")
        return detail

    monkeypatch.setattr(board, "card", taken_back_afterwards)
    with pytest.raises(NotReadyError):
        asyncio.run(port.joining.begin("hafen", number, unchecked=False))
    assert port.wanted == []


def test_a_main_branch_that_was_red_before_is_nobodys_fault(port: Port) -> None:
    pier = port.pier
    first, second = pier.checked(), pier.checked()
    pier.fails |= {first: main_red()}
    port.tend(times=3)
    assert pier.desk.card(first).column is Column.DONE
    assert (port.queue.stop, port.queue.stopped_at) == (Stop.MAIN_RED, first)
    assert port.waiting == {first: None, second: None}
    port.restart()
    port.tend()
    assert port.queue.stop is Stop.MAIN_RED, "auch nach einem Neustart"
    del pier.fails[first]
    port.queueing.go_on("hafen")
    port.tend(times=2)
    assert pier.merged == [first, second]


@pytest.mark.parametrize(
    ("failure", "stop"), [(Failure.REFUSED, Stop.REFUSED), (Failure.PROTECTED, Stop.PROTECTED)]
)
def test_what_origin_refuses_it_refuses_for_all(port: Port, failure: Failure, stop: Stop) -> None:
    number = port.pier.checked()
    port.pier.fails[number] = MergeError(failure, sentence("merge.refused"))
    port.tend(times=3)
    assert (port.queue.stop, len(port.wanted)) == (stop, 1)


def test_the_button_stops_it_and_what_runs_goes_to_the_end(port: Port) -> None:
    pier = port.pier
    first, second = pier.checked(), pier.checked()
    port.go.clear()
    port.round()
    port.queueing.halt("hafen")
    port.go.set()
    port.settled()
    port.tend(times=2)
    assert (pier.merged, port.queue.stop) == ([first], Stop.BY_HAND)
    port.queueing.go_on("hafen")
    port.tend()
    assert pier.merged == [first, second]


def test_switched_off_while_one_runs(port: Port) -> None:
    pier = port.pier
    first, _ = pier.checked(), pier.checked()
    pier.fails[first] = conflict()
    port.go.clear()
    port.round()
    port.queueing.change(
        "hafen", lambda each: replace(each, merging=each.merging.by_itself(on=False))
    )
    port.round()
    queue = port.queue
    assert (queue.on, queue.waiting) == (False, ())
    assert queue.running
    port.go.set()
    port.settled()
    port.tend()
    assert pier.desk.card(first).column is Column.NEXT, "auch das Zurückgeben gehört dazu"
    assert (len(port.wanted), port.queueing.shown()) == (1, {})


def test_halted_when_off_nothing_is_remembered(port: Port) -> None:
    pier = port.pier
    pier.office = replace(pier.office, merging=OfficeMerging("make"))
    port.queueing.halt("hafen")
    assert pier.office.merging == OfficeMerging("make")
    with pytest.raises(UnknownOfficeError):
        port.queueing.halt("weg")


def test_the_choice_counts_before_the_list_of_offices_knows(port: Port) -> None:
    pier = port.pier
    pier.checked()
    port.queueing.halt("hafen")
    port.stale = True
    port.round()
    assert (port.queue.stop, port.wanted) == (Stop.BY_HAND, [])
    port.queueing.go_on("hafen")
    port.shown_offices = (replace(pier.office, merging=pier.office.merging.stopping(Stop.BY_HAND)),)
    port.round()
    assert (port.queue.stop, port.wanted) == (None, []), "es fragt erst, wenn beide es wissen"
    port.stale = False
    port.tend()
    assert len(port.wanted) == 1


def test_cancelled_by_hand_it_does_not_begin_again(port: Port) -> None:
    number = port.pier.checked()
    port.go.clear()
    port.round()
    port.joining.cancel("hafen", number)
    port.go.set()
    port.settled()
    port.tend(times=2)
    assert (port.queue.stop, len(port.wanted)) == (Stop.BY_HAND, 1)


def test_closing_the_program_is_no_reason_to_stop(port: Port) -> None:
    number = port.pier.checked()
    port.go.clear()
    port.round()
    port.go.set()
    port.joining.close()
    port.settled()
    if not port.pier.merged:  # Je nachdem, wer schneller war.
        assert port.pier.office.merging.stop is None
    port.restart()
    port.tend(times=2)
    assert port.pier.merged == [number]


def test_after_closing_nothing_begins(port: Port) -> None:
    port.pier.checked()
    port.joining.close()
    port.tend()
    assert port.wanted == []


def test_in_the_evening_and_on_hold_nothing_begins(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    plain = pier.office
    pier.office = replace(plain, evening=Evening(NOON, home=False, told={}))
    port.tend()
    assert port.queue.stop is Stop.EVENING
    pier.office = replace(plain, dispatch=OfficeDispatch(on=True, resting=NOON))
    port.tend()
    assert port.queue.stop is Stop.EVENING
    pier.office = plain
    held = person("a", mailbox="k", pause=Pause.STOPPED)
    port.people = (
        held,
        person("b", mailbox="k"),
        person("weg", mailbox="k", condition=Condition.AWAY),
        person("ohne"),
        person("fremd", office="werft", mailbox="k"),
    )
    port.pier.branch(number, unpushed=1)
    port.tend()
    assert port.queue.stop is None, "einer arbeitet noch"
    pier.branch(number)
    port.people = (held, *port.people[2:])
    port.tend()
    assert (port.queue.stop, port.wanted) == (Stop.HOLD, [])
    port.people = ()
    port.tend()
    assert pier.merged == [number]


def test_an_evening_that_begins_just_now_still_counts(port: Port) -> None:
    """Zwischen dem Nachsehen und dem Beginn."""
    pier = port.pier
    pier.checked()
    begin = port.joining.begin

    async def late(*given: Any, **options: Any) -> None:
        pier.office = replace(pier.office, evening=Evening(NOON, home=False, told={}))
        await begin(*given, **options)

    port.joining.begin = late  # pyright: ignore[reportAttributeAccessIssue]
    port.tend()
    pier.office = replace(pier.office, evening=None)
    port.joining.begin = begin
    assert port.wanted == []
    port.tend()
    assert len(port.wanted) == 1, "gewartet wird deshalb nicht"


def test_nothing_is_moved_while_it_stands_still(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.good[f"karte-{number}-kran"] = False
    port.queueing.halt("hafen")
    port.tend(times=2)
    assert pier.desk.card(number).column is Column.DONE
    assert port.waiting == {number: f"In karte-{number}-kran kam nach dem Prüfen noch etwas dazu."}


# Störungen


def test_trouble_lets_the_card_wait_and_the_next_one_goes(port: Port) -> None:
    pier = port.pier
    first, second = pier.checked(), pier.checked()
    pier.fails[first] = MergeError(Failure.TROUBLE, sentence("git.missing"))
    port.tend(times=3)
    assert pier.merged == [second]
    assert port.waiting[first]
    del pier.fails[first]
    port.now += PAUSE
    port.tend()
    assert pier.merged == [second, first]


def test_go_on_ends_the_wait(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = MergeError(Failure.TROUBLE, sentence("git.missing"))
    port.tend()
    del pier.fails[number]
    port.opens("werft")
    port.queueing.go_on("werft")
    port.tend()
    assert pier.merged == []
    port.queueing.go_on("hafen")
    port.tend()
    assert pier.merged == [number]


def test_a_board_that_is_locked_just_then_is_tried_again_later(
    port: Port, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()

    def locked(*_: object) -> bool:
        raise BoardError(sentence("board.locked"))

    monkeypatch.setattr(pier.desk.board.landing, "bounce", locked)
    port.tend(times=3)
    assert "Nach dem Zusammenführen" in caplog.text
    assert (len(port.wanted), pier.desk.card(number).column) == (1, Column.DONE)
    monkeypatch.undo()
    port.now += PAUSE
    port.tend()
    assert last_words(pier, number)[0] is What.BOUNCED


def test_a_choice_that_cannot_be_saved_does_not_count(port: Port) -> None:
    number = port.pier.checked()
    port.full = True
    with pytest.raises(PermissionError):
        port.queueing.halt("hafen")
    port.tend()
    assert port.pier.merged == [number]


def test_a_click_in_between_is_not_the_cards_fault(port: Port) -> None:
    pier = port.pier
    first, second = pier.checked(), pier.checked()
    port.go.clear()
    begin = port.joining.begin

    async def later(*given: Any, **options: Any) -> None:
        port.joining.begin = begin
        await begin("hafen", second, unchecked=False)
        await begin(*given, **options)

    port.joining.begin = later  # pyright: ignore[reportAttributeAccessIssue]
    port.round()
    running = port.queue.running
    assert running
    assert (running.number, running.alone) == (second, False)
    port.go.set()
    port.settled()
    port.tend()
    assert pier.merged == [second, first]
    assert pier.desk.detail(second).entries[-1].who == USER


def test_what_only_the_click_finds_out_makes_the_card_wait(port: Port) -> None:
    """Etwa ein Pull Request, den erst die frische Frage an den Dienst zeigt."""
    pier = port.pier
    number = pier.checked()

    async def refuse(*_: Any, **__: Any) -> None:
        raise NotReadyError(sentence("merge.service_silent"))

    port.joining.begin = refuse  # pyright: ignore[reportAttributeAccessIssue]
    port.tend()
    assert port.waiting == {number: german(sentence("merge.service_silent"))}


def test_what_cannot_be_found_is_left_alone(port: Port) -> None:
    pier = port.pier
    pier.checked()
    pier.office = replace(pier.office, found=False)
    port.tend()
    pier.office = replace(pier.office, found=True)
    pier.broken = "kaputt"
    port.tend()
    assert (port.wanted, port.waiting) == ([], {})


# Neustart


def test_after_a_restart_each_card_is_merged_once(port: Port) -> None:
    pier = port.pier
    numbers = [pier.checked() for _ in range(3)]
    port.tend()
    port.restart()
    port.tend(times=3)
    assert pier.merged == numbers
    for number in numbers:
        assert pier.desk.history(number).count(What.MERGED) == 1


def test_after_a_restart_the_first_failure_still_counts(port: Port) -> None:
    pier = port.pier
    number = pier.checked()
    pier.fails[number] = conflict()
    port.tend()
    port.restart()
    pier.again(number, Column.DONE)
    port.tend()
    assert pier.desk.card(number).meant_for == Meant("Leitung")
