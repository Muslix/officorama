"""Verwaiste Karten: wer sie beim Start bekommt, was am Board steht und was das Zustellen tut
(ADR 0070). Immer gilt: Keine Karte hat zwei Besitzer, und wer noch da ist, verliert keine."""

from collections.abc import Callable, Collection
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from officorama.board.adapters import mcp_call
from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column
from officorama.board.domain.history import What
from officorama.board.domain.refusals import BoardError, Reason
from officorama.buero.adapters.session_starts import SessionStarts
from officorama.buero.application.commands import Commands
from officorama.buero.application.continuing import Continuing
from officorama.buero.application.rehoming import Rehoming
from officorama.buero.application.staff import Staff
from officorama.buero.application.starting import ON_THE_WAY, Starting
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.orphans import NotOrphanedError, Orphan, holding_up, orphans_of
from officorama.buero.domain.readings import Condition, Office, Person, Relief
from officorama.buero.domain.squads import SquadMember
from officorama.buero.domain.starting import RoleStartingError, first_task
from officorama.buero.domain.state import Readings, assemble
from officorama.shared.language import Language, sentence
from officorama.steuerung.application.launching import Launcher
from officorama.steuerung.application.steering import Steering
from tests.unit.boards import ART, GAME, SECOND_GAME, Desk, refused, rename
from tests.unit.offices import NOON, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.test_dispatching import World
from tests.unit.test_starting import (
    FOLDER,
    AccessFiles,
    FakeOrders,
    FakeShelf,
    FakeTerminals,
    Folders,
    PeopleFile,
    PlacesFile,
    Running,
)

OWN = "Bau zuerst den Kran."


class Harbour:
    """Ein Büro mit echtem Board und echtem Startweg. Nur Fenster und Prozesse sind erfunden."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.now = NOON
        self.desk = Desk(folder)
        self.board = self.desk.board
        self.office = Office("hafen", "Hafen", FOLDER)
        self.people: tuple[Person, ...] = ()
        self.terminals, self.orders = FakeTerminals(), FakeOrders()
        self.ids = iter(f"p-{number}" for number in range(1, 99))
        self.sessions = iter(f"s-{number}" for number in range(1, 99))
        self.breaks_at: str | None = None
        """Bei wessen Karten das Board gerade nicht will."""
        self.post = FakeMailboxes()
        self.open()

    def passes_on(
        self, office: str, person: str, to: Actor, only: Collection[int] | None = None
    ) -> Collection[int]:
        if person == self.breaks_at:
            raise BoardError(sentence("cards.empty_board"))
        return self.board.pass_on(office, person, to, only)

    def open(self) -> None:
        """Das Büro startet neu: Was es sich nur merkte, ist weg."""
        steering = Steering(self.post, FakeEnclosures(), lambda: self.now, lambda: "k")
        self.staff = Staff(
            PeopleFile(self.folder), PlacesFile(self.folder), lambda: self.now, self.ids.__next__
        )
        starts = SessionStarts(
            Launcher(steering, self.terminals, self.orders, Running, lambda: self.now),
            lambda _: (),
            self.staff,
            Folders(),
            AccessFiles(self.folder, "python"),
            self.sessions.__next__,
            lambda _, __: nullcontext(()),
            FakeShelf(),
            lambda: None,
            does=lambda _, __: "",
            pass_on=self.passes_on,
        )
        self.starting = Starting(
            starts,
            lambda: (self.office,),
            lambda: self.people,
            dict,
            lambda: self.now,
            continuing=Continuing(self.board, lambda: self.people),
        )
        commands = Commands(steering, lambda: (self.office,), lambda: self.people)
        self.rehoming = Rehoming(self.board, commands, self.readings)

    def readings(self) -> Readings:
        return Readings(
            offices=(self.office,),
            people=self.people,
            boards=Counting(BoardFile(self.folder)).tallies(),
            coming={"hafen": self.starting.coming("hafen", ["Spiel", "Grafik"])},
        )

    def has(self, who: Actor, *, handover: bool = False) -> int:
        """Eine Karte in Arbeit bei jemandem, der damals da war."""
        number = self.desk.add(meant_for=Meant(who.name, who.id))
        self.board.take("hafen", number, who)
        if handover:
            self.board.hand_over("hafen", number, "Der Greifer hält.", who)
        return number

    def holder(self, number: int) -> Actor | None:
        return self.desk.card(number).holder

    def comes(self, who: str, role: str | None = "Spiel", **values: object) -> None:
        self.post.reports(f"k-{who}")
        known: dict[str, object] = {"name": who, "role": role, "mailbox": f"k-{who}"}
        self.people = (*self.people, person(who, **(known | values)))  # pyright: ignore[reportArgumentType]

    def entry(self, who: Actor) -> str:
        """Was sie beim Start von selbst liest."""
        return mcp_call.desk_of(str(self.folder), "hafen", who.id).unasked()

    def later(self) -> None:
        """Lange genug, dass niemand mehr auf dem Weg ist."""
        self.now += ON_THE_WAY

    @property
    def orphans(self) -> dict[int, tuple[str, ...]]:
        """Je verwaister Karte, wem der Nutzer sie geben kann."""
        found = self.readings().orphans("hafen")
        return {each.number: tuple(heir.id for heir in each.heirs) for each in found}


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


# --- Beim Start --------------------------------------------------------------------------------


@pytest.mark.parametrize("handover", [True, False])
def test_with_an_own_task_the_cards_come_along_and_can_be_handed_in(
    harbour: Harbour, handover: bool
) -> None:
    number = harbour.has(GAME, handover=handover)
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    fresh = harbour.holder(number)
    assert fresh is not None
    assert (fresh.id, fresh.role) == ("p-1", "Spiel")
    assert harbour.desk.history(number).count(What.PASSED_ON) == 1
    with refused(Reason.NOT_YOURS):
        harbour.board.submit("hafen", number, GAME)
    mcp_call.desk_of(str(harbour.folder), "hafen", fresh.id).submit(number, reason="Kein Code")
    assert harbour.desk.card(number).column is Column.CHECKING


def test_all_orphans_of_the_role_go_to_the_first_session_and_none_to_the_second(
    harbour: Harbour,
) -> None:
    first, second, foreign = harbour.has(GAME), harbour.has(SECOND_GAME), harbour.has(ART)
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    harbour.comes("p-1")
    later = harbour.has(Actor("p-weg", "Spiel 3", "Spiel"))
    harbour.starting.start("hafen", "Spiel", assignment=OWN, anyway=True)
    holders = [harbour.holder(each) for each in (first, second, foreign, later)]
    assert [each and each.id for each in holders] == ["p-1", "p-1", ART.id, "p-weg"]


def test_whoever_is_still_here_keeps_their_card(harbour: Harbour) -> None:
    number, gone = harbour.has(GAME), harbour.has(SECOND_GAME)
    # Sie sitzt noch da, nur ohne ihre Rolle: So lässt sich die Rolle neu starten.
    harbour.comes(GAME.id, role=None)
    old = SquadMember("Spiel", task=OWN, relieves=GAME)
    harbour.starting.muster("hafen", old)
    assert harbour.holder(number) == GAME
    fresh = harbour.holder(gone)
    assert fresh is not None
    assert fresh.id == "p-1"


def test_an_old_session_that_comes_back_finds_its_card_with_the_new_one(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    harbour.comes(GAME.id)
    harbour.comes("p-1")
    fresh = harbour.holder(number)
    assert fresh is not None
    assert fresh.id == "p-1"
    assert harbour.orphans == {}


def test_started_twice_nothing_moves_a_second_time(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    with pytest.raises(RoleStartingError):
        harbour.starting.start("hafen", "Spiel", assignment=OWN)
    harbour.starting.start("hafen", "Spiel", assignment=OWN, anyway=True)
    fresh = harbour.holder(number)
    assert fresh is not None
    assert fresh.id == "p-1"
    assert harbour.desk.history(number).count(What.PASSED_ON) == 1


def test_of_two_starts_at_once_one_gets_all_cards(harbour: Harbour) -> None:
    numbers = [harbour.has(GAME), harbour.has(SECOND_GAME)]

    def start(_: int) -> None:
        harbour.starting.start("hafen", "Spiel", assignment=OWN, anyway=True)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(start, range(2)))
    holders = {holder.id for each in numbers if (holder := harbour.holder(each))}
    assert len(holders) == 1
    assert holders <= {"p-1", "p-2"}
    assert [harbour.desk.history(each).count(What.PASSED_ON) for each in numbers] == [1, 1]


def test_switched_off_nothing_comes_along(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.office = replace(harbour.office, carries_on=False)
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    assert harbour.holder(number) == GAME


def test_a_start_that_fails_gives_every_card_back_to_whom_it_had(harbour: Harbour) -> None:
    numbers = [harbour.has(GAME), harbour.has(SECOND_GAME)]
    harbour.terminals.fails = OSError("voll")
    with pytest.raises(OSError, match="voll"):
        harbour.starting.start("hafen", "Spiel", assignment=OWN)
    assert [harbour.holder(each) for each in numbers] == [GAME, SECOND_GAME]


def test_if_the_board_fails_halfway_the_first_card_goes_back_too(harbour: Harbour) -> None:
    numbers = [harbour.has(GAME), harbour.has(SECOND_GAME)]
    harbour.breaks_at = SECOND_GAME.id
    with pytest.raises(BoardError):
        harbour.starting.start("hafen", "Spiel", assignment=OWN)
    assert [harbour.holder(each) for each in numbers] == [GAME, SECOND_GAME]


def test_after_a_restart_in_between_the_next_start_gets_the_card(harbour: Harbour) -> None:
    """Das Büro endete, als die Karte schon weitergegeben und noch kein Fenster offen war."""
    number = harbour.has(GAME)
    never = Actor(harbour.staff.expect("s-nie", "hafen", "Spiel", "Spiel"), "Spiel", "Spiel")
    harbour.board.pass_on("hafen", GAME.id, never)
    harbour.open()
    with pytest.raises(RoleStartingError):  # Vielleicht kommt sie noch.
        harbour.starting.start("hafen", "Spiel", assignment=OWN)
    assert harbour.holder(number) == never
    harbour.later()
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    fresh = harbour.holder(number)
    assert fresh is not None
    assert fresh.id not in (never.id, GAME.id)


def test_a_renamed_role_gets_the_cards_of_its_old_name(harbour: Harbour) -> None:
    number = harbour.has(GAME, handover=True)
    rename(harbour.board, "hafen", "Spiel", "Grafik")
    harbour.starting.start("hafen", "Grafik", assignment=OWN)
    fresh = harbour.holder(number)
    assert fresh is not None
    assert (fresh.id, fresh.role) == ("p-1", "Grafik")


def test_among_several_cards_the_entry_shows_the_one_with_the_handover(harbour: Harbour) -> None:
    """Der Auftrag zum Weitermachen nennt die Übergabe im Einstieg, also muss sie dort stehen."""
    harbour.has(GAME)
    handed = harbour.has(SECOND_GAME, handover=True)
    harbour.starting.start("hafen", "Spiel")
    fresh = harbour.holder(handed)
    assert fresh is not None
    assert first_task("Spiel") in harbour.orders.written[0][2]
    assert "Der Greifer hält." in harbour.entry(fresh)


def test_the_entry_names_the_card_also_with_an_own_task(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    fresh = harbour.holder(number)
    assert fresh is not None
    assert f"Deine Karte {number}: Kran" in harbour.entry(fresh)
    assert first_task("Spiel") not in harbour.orders.written[0][2]


# --- Am Board ----------------------------------------------------------------------------------


def test_an_orphan_is_offered_to_whoever_has_the_role(harbour: Harbour) -> None:
    number, foreign = harbour.has(GAME), harbour.has(ART)
    harbour.desk.add()  # Unter „Als Nächstes“ hat sie noch niemand.
    assert harbour.orphans == {number: (), foreign: ()}
    harbour.comes("a", condition=Condition.AWAY)
    harbour.comes("b", relief=Relief(NOON, "1", "Spiel"))
    harbour.comes("c")
    harbour.comes("d")
    harbour.comes("fremd", office="werft")
    assert harbour.orphans == {number: ("c", "d"), foreign: ()}
    harbour.has(Actor("c", "c", "Spiel"))
    assert harbour.orphans[number] == ("d", "c")  # Wer nichts hat, zuerst.
    harbour.comes(GAME.id)
    assert harbour.orphans == {foreign: ()}


def test_what_the_user_has_is_no_orphan(harbour: Harbour) -> None:
    number = harbour.desk.add()
    harbour.board.take("hafen", number, USER)
    harbour.comes("a")
    assert harbour.orphans == {}


def test_while_someone_with_the_role_starts_nobody_else_inherits(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.starting.start("hafen", "Spiel", assignment=OWN)
    harbour.comes("b")
    assert harbour.orphans == {number: ()}
    harbour.later()
    assert harbour.orphans == {number: ("b",)}


def test_one_click_gives_the_card_away_and_tells_the_heir(harbour: Harbour) -> None:
    number, other = harbour.has(GAME, handover=True), harbour.has(GAME)
    harbour.comes("a")
    harbour.office = replace(harbour.office, language=Language.ENGLISH)
    harbour.rehoming.give("hafen", number, "a")
    assert harbour.holder(number) == Actor("a", "a", "Spiel")
    assert harbour.holder(other) == GAME  # Jede Karte hat ihren eigenen Knopf.
    assert harbour.desk.history(number)[-1] is What.PASSED_ON
    [letter] = harbour.post.boxes["k-a"].letters
    assert f"Card {number} “Kran” is yours now." in letter.text
    with pytest.raises(NotOrphanedError):  # Der zweite Klick
        harbour.rehoming.give("hafen", number, "a")
    assert len(harbour.post.boxes["k-a"].letters) == 1


def test_a_heir_the_office_cannot_write_to_gets_the_card_all_the_same(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.people = (person("a", role="Spiel", mailbox=None),)
    harbour.rehoming.give("hafen", number, "a")
    holder = harbour.holder(number)
    assert holder is not None
    assert holder.id == "a"


def test_only_an_orphan_goes_and_only_to_the_same_role(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.comes("a")
    harbour.comes("g", role="Grafik")
    for office, card, heir, error in (
        ("werft", number, "a", UnknownOfficeError),
        ("hafen", number + 1, "a", NotOrphanedError),
        ("hafen", number, "g", NotOrphanedError),
    ):
        with pytest.raises(error):
            harbour.rehoming.give(office, card, heir)
    harbour.comes(GAME.id)  # Die alte Sitzung ist wieder da.
    with pytest.raises(NotOrphanedError):
        harbour.rehoming.give("hafen", number, "a")
    assert harbour.holder(number) == GAME


def test_if_the_card_moved_since_the_last_look_nobody_loses_it(harbour: Harbour) -> None:
    number = harbour.has(GAME)
    harbour.comes("a")
    stale = harbour.readings()
    harbour.board.pass_on("hafen", GAME.id, SECOND_GAME)
    late = Rehoming(harbour.board, Commands(None, tuple, tuple), lambda: stale)
    with pytest.raises(NotOrphanedError):
        late.give("hafen", number, "a")
    assert harbour.holder(number) == SECOND_GAME


def test_the_first_orphan_of_a_role_holds_it_up() -> None:
    orphans = (Orphan(3, GAME), Orphan(4, SECOND_GAME), Orphan(5, ART))
    assert [holding_up(role, orphans) for role in ("spiel", "Grafik", "Tester", None)] == [
        3,
        5,
        None,
        None,
    ]


def test_an_office_whose_board_was_never_read_has_no_orphans() -> None:
    assert Readings(boards=None).orphans("hafen") == ()


# --- Zustellen ---------------------------------------------------------------------------------


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def orphan(world: World, role: str = "Spiel") -> int:
    number = world.add("Greifer", role=role)
    world.board.take("hafen", number, Actor("alt", "Gestern", role))
    return number


def rounds(world: World, times: int = 3) -> None:
    for _ in range(times):
        world.dispatching.tend()
        world.now += timedelta(seconds=30)


def test_with_an_orphan_nobody_of_the_role_gets_a_new_card_by_themselves(world: World) -> None:
    stuck, waiting = orphan(world), world.add()
    world.comes("b")
    world.comes("g", role="Grafik")
    beside = world.add(role="Grafik")
    rounds(world)
    delivered = {out.number for out in world.readings().at_board["hafen"].dispatch.out}
    assert delivered == {beside}  # Andere Rollen warten nicht mit.
    [office] = assemble(world.now, world.readings(), ()).offices
    a = next(each for each in office.members if each.person.id == "a")
    assert a.next_card is not None
    assert (a.next_card.number, a.comes_alone, a.held_up_by) == (waiting, False, stuck)
    # Hat sie jemand, geht es für die andere weiter.
    world.board.pass_on("hafen", "alt", Actor("a", "a", "Spiel"))
    rounds(world)
    [out] = [each for each in world.readings().at_board["hafen"].dispatch.out if each.to.id == "b"]
    assert out.number == waiting


def test_the_user_may_still_give_a_card_and_going_on_alone_waits(world: World) -> None:
    orphan(world)
    number = world.add()
    assert not world.dispatching.reserve("a", number, alone=True)
    assert world.dispatching.reserve("a", number, alone=False)
    world.dispatching.release("a", number)
    assert world.dispatching.give("a") == number


def test_the_rule_needs_no_clock(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    number = desk.in_column(Column.RUNNING)
    board = Counting(BoardFile(tmp_path)).tallies()["hafen"]
    look: Callable[..., tuple[Orphan, ...]] = orphans_of
    assert look("hafen", board, ()) == (Orphan(number, GAME),)
    assert isinstance(desk.board, Board)
