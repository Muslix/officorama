"""Karten zustellen, von selbst und auf Knopfdruck: jede Grenze, und jede Karte geht genau einmal
hinaus (Spec 8). Board und Briefkästen sind die echten Regeln, die Personen legt der Test hin."""

import logging
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import THE_OFFICE, USER, Actor, Meant
from officorama.board.domain.card import Column, Priority, Texts
from officorama.board.domain.catching_up import CatchUp, first_step
from officorama.board.domain.history import What
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.rules import Draft
from officorama.buero.application.commands import Commands
from officorama.buero.application.dispatching import Dispatching
from officorama.buero.domain.checking import Stage as CheckStage
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.dispatching import Halt, NotFreeError, NothingNextError
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.helpers import Helper, HelperKind, Helpers
from officorama.buero.domain.merging import OfficeMerging
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import (
    Condition,
    Limit,
    Limits,
    Office,
    Pause,
    Person,
    Relief,
)
from officorama.buero.domain.recasting import with_checking
from officorama.buero.domain.signals import Broken, Signals
from officorama.buero.domain.state import Member, OfficeState, Readings, assemble
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.helper import Does, Stage
from officorama.sitzungen.domain.journal import Heard
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.post import DeliveredError, Letter
from tests.unit.boards import meant_before, moved_out
from tests.unit.offices import NOON, person
from tests.unit.post import FakeEnclosures, FakeMailboxes

LONG_AGO = NOON - timedelta(hours=1)


class Post(FakeMailboxes):
    """Zurückziehen lässt sich nur, was noch niemand gelesen hat."""

    def withdraw(self, mailbox: str, letter: str) -> tuple[str, ...]:
        if any(each.id == letter and each.delivered for each in self._box(mailbox).letters):
            raise DeliveredError
        return super().withdraw(mailbox, letter)


class World:
    """Das Büro „hafen“ mit Spiel (`a`) und auf Wunsch weiteren. Alle sind lange frei."""

    def __init__(self, folder: Path) -> None:
        self.now = NOON
        self.office = Office("hafen", "Hafen", "D:\\Hafen", dispatch=OfficeDispatch(on=True))
        self.folder = folder
        self.store = BoardFile(folder)
        self.board = Board(self.store, self.clock)
        self.post = Post()
        self.staff: dict[str, Person] = {}
        self.week: float | None = 40
        self.helpers = Helpers()
        self.full = False
        """Einstellungen lassen sich nicht speichern."""
        self.while_reading: Callable[[], object] = lambda: None
        self.stale = False
        """Die Liste der Büros zeigt noch, was vor der letzten Wahl galt."""
        self.comes("a")
        self.restart()

    def clock(self) -> datetime:
        return self.now

    def restart(self) -> None:
        """Das Programm beginnt neu: Was es sich nur merkte, ist weg."""
        self.steering = Steering(self.post, FakeEnclosures(), self.clock, lambda: "geheim")
        self.commands = Commands(self.steering, lambda: (self.office,), self.people)
        self.delivering = Delivering(BoardFile(self.folder), self.clock)
        self.dispatching = Dispatching(
            self.delivering,
            self.commands,
            self,  # pyright: ignore[reportArgumentType]
            self.readings,
            self.clock,
        )

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        if self.full:
            raise PermissionError
        self.saved = change(self.office)
        if not self.stale:
            self.office = self.saved

    def comes(self, who: str, role: str | None = "Spiel", **values: object) -> None:
        self.post.reports(f"k-{who}")
        known: dict[str, object] = {
            "name": who,
            "role": role,
            "condition": Condition.FREE,
            "since": LONG_AGO,
            "mailbox": f"k-{who}",
        }
        self.staff[who] = person(who, **(known | values))  # pyright: ignore[reportArgumentType]

    def set(self, who: str, **values: Any) -> None:
        self.staff[who] = replace(self.staff[who], **values)

    def people(self) -> tuple[Person, ...]:
        return tuple(
            replace(each, letters=self.post.boxes[each.mailbox].letters) if each.mailbox else each
            for each in self.staff.values()
        )

    def readings(self) -> Readings:
        limits = None
        if self.week is not None:
            limits = Limits(Limit(self.week, NOON + timedelta(days=2)), None, NOON)
        readings = Readings(
            offices=(self.office,),
            people=self.people(),
            boards=Counting(BoardFile(self.folder)).tallies(),
            limits=limits,
            helpers=self.helpers,
            passed=self.dispatching.passed,
        )
        self.while_reading()
        return readings

    def add(self, title: str = "Kran", role: str | None = "Spiel", **values: Any) -> int:
        draft = Draft(Texts(title), Column.NEXT, meant_for=Meant(role) if role else None)
        return self.board.create("hafen", replace(draft, **values), USER)

    def to_check(self, builder: str = "a") -> int:
        number = self.add(role=self.staff[builder].role)
        self.board.take("hafen", number, self.actor(builder))
        self.board.submit("hafen", number, self.actor(builder))
        return number

    def actor(self, who: str) -> Actor:
        return Actor(who, self.staff[who].name, self.staff[who].role)

    def tend(self, times: int = 1) -> None:
        for _ in range(times):
            self.dispatching.tend()

    def later(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)

    def letters(self, who: str = "a") -> tuple[Letter, ...]:
        return self.post.boxes[f"k-{who}"].letters

    def reads(self, who: str = "a") -> None:
        """Der Hook holt ab, was da ist."""
        read = tuple(replace(each, delivered=self.now) for each in self.letters(who))
        self.post.reports(f"k-{who}", letters=read)

    def works(self, who: str = "a") -> None:
        self.set(who, condition=Condition.WORKING, since=self.now)

    def is_free(self, who: str = "a") -> None:
        self.set(who, condition=Condition.FREE, since=self.now)

    def history(self, number: int) -> list[What]:
        return [entry.what for entry in self.board.card("hafen", number).entries][1:]

    def shown(self) -> OfficeState:
        return assemble(self.now, self.readings(), ()).offices[0]

    def member(self, who: str = "a") -> Member:
        return next(each for each in self.shown().members if each.person.id == who)

    def set_dispatch(self, **values: Any) -> None:
        self.office = replace(self.office, dispatch=replace(self.office.dispatch, **values))


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


# Der übliche Weg


def test_who_is_free_gets_the_next_card(world: World) -> None:
    world.add("Boje", priority=Priority.LOW)
    number = world.add("Kran")
    world.tend(times=3)
    [letter] = world.letters()
    assert letter.text.startswith(f"Nächste Karte: {number} „Kran“, vom Büro zugestellt.")
    assert world.history(number) == [What.DELIVERED]
    delivered = world.member().delivered
    assert delivered
    assert (delivered.number, delivered.since) == (number, NOON)


def test_two_cards_in_a_row_without_anyone_doing_anything(world: World) -> None:
    first, second = world.add("Kran"), world.add("Steg")
    for number in (first, second):
        world.tend()
        assert f" {number} " in world.letters()[-1].text
        world.reads()
        world.later(1)
        world.works()
        world.board.take("hafen", number, world.actor("a"))
        world.tend()
        world.later(600)
        world.board.submit("hafen", number, world.actor("a"))
        world.is_free()
        world.tend()  # Eben erst frei: noch nicht.
        assert len(world.letters()) == (1 if number == first else 2)
        world.later(10)
    world.tend()
    assert len(world.letters()) == 2  # Geprüft wird nicht von dem, der es gebaut hat.


def test_two_of_one_role_get_different_cards(world: World) -> None:
    world.comes("b", since=LONG_AGO - timedelta(hours=1))
    first, second, third = (world.add(title) for title in ("Kran", "Steg", "Boje"))
    world.tend(times=3)
    # Wer am längsten nichts zu tun hat, bekommt die erste.
    assert [f" {first} " in world.letters("b")[0].text, f" {second} " in world.letters()[0].text]
    assert (len(world.letters()), len(world.letters("b"))) == (1, 1)
    assert world.history(third) == []


def test_a_finished_card_is_for_the_tester(world: World) -> None:
    number = world.to_check()
    world.comes("b")
    world.comes("t", "Tester")
    world.tend()
    assert "zum Prüfen" in world.letters("t")[0].text
    assert (world.letters(), world.letters("b")) == ((), ())
    assert world.history(number)[-1] is What.DELIVERED


def test_without_a_tester_somebody_else_checks(world: World) -> None:
    world.to_check()
    world.comes("l", "Leitung", since=LONG_AGO - timedelta(hours=5))
    world.comes("b")
    world.comes("t", "Tester", mailbox=None)  # Ihn erreicht das Büro nicht.
    world.tend()
    assert [len(world.letters(who)) for who in "abl"] == [0, 1, 0]


def test_it_never_starts_anyone(world: World) -> None:
    number = world.add(role="Grafik")
    world.set("a", condition=Condition.AWAY)
    world.tend()
    assert world.history(number) == []


# Wer frei ist


@pytest.mark.parametrize(
    "values",
    [
        {"condition": Condition.WORKING},
        {"condition": Condition.WAITING_FOR_USER},
        {"condition": Condition.ON_HOLD, "pause": Pause.STOPPED},
        {"pause": Pause.STOPPING},
        {"condition": Condition.AWAY},
        {"role": None},
        {"relief": Relief(NOON, "1", "Spiel")},
        {"since": NOON - timedelta(seconds=9)},
        {"signals": Signals(NOON, Heard(NOON, NOON), in_turn=False, broken=Broken(NOON))},
    ],
)
def test_only_who_is_free(world: World, values: dict[str, object]) -> None:
    number = world.add()
    world.set("a", **values)
    world.tend()
    assert world.history(number) == []


def test_who_has_no_mailbox_gets_nothing(world: World) -> None:
    world.add()
    world.set("a", mailbox=None)
    world.tend()
    assert world.letters() == ()


def test_who_has_a_card_already_gets_no_second(world: World) -> None:
    world.board.take("hafen", world.add(), world.actor("a"))
    world.add()
    world.tend()
    assert world.letters() == ()


def test_what_the_user_wrote_comes_first(world: World) -> None:
    number = world.add()
    world.commands.write("a", "Schau dir bitte das Tor an")
    world.tend()
    assert world.history(number) == []
    world.reads()
    world.tend()
    assert world.history(number) == []
    world.later(120)
    world.tend()
    assert world.history(number) == [What.DELIVERED]


@pytest.mark.parametrize(
    "values",
    [
        {"untouched": ("1",)},
        {"terminal": Terminal("k-a", False, LONG_AGO, marked="m-1")},
    ],
)
def test_who_stands_still_gets_nothing_more(world: World, values: dict[str, object]) -> None:
    number = world.add()
    world.set("a", **values)
    world.later(600)
    world.tend()
    assert world.history(number) == []


def test_a_helper_still_works_for_them(world: World) -> None:
    number = world.add()
    helper = Helper(
        id="h-1",
        kind=HelperKind.SUBAGENT,
        office="hafen",
        session="a",
        name="",
        title="",
        task="",
        stage=Stage.WORKING,
        does=next(iter(Does)),
        sentence="",
        since=NOON,
        ended=None,
        tokens=None,
        model="",
        effort=None,
        folder="",
    )
    world.helpers = Helpers((helper,))
    world.tend()
    assert world.history(number) == []
    world.helpers = Helpers((replace(helper, ended=NOON),))
    world.tend()
    assert world.history(number) == [What.DELIVERED]


# Grenzen


def test_off_nothing_goes_out_by_itself(world: World) -> None:
    number = world.add()
    world.set_dispatch(on=False)
    world.tend()
    assert (world.history(number), world.shown().halt) == ([], Halt.OFF)


def test_no_more_at_once_than_set(world: World) -> None:
    world.set_dispatch(at_once=3)
    world.comes("g", "Grafik", condition=Condition.WORKING)
    world.comes("p", "Performance", condition=Condition.WAITING_FOR_USER)
    world.comes("weg", condition=Condition.AWAY)
    world.comes("b")
    for _ in range(2):
        world.add()
    world.tend(times=2)
    assert len(world.letters()) + len(world.letters("b")) == 1
    assert world.shown().halt is Halt.FULL
    world.is_free("g")
    world.tend()
    assert len(world.letters()) + len(world.letters("b")) == 2


@pytest.mark.parametrize(("percent", "goes"), [(89.9, True), (90.0, False), (None, True)])
def test_the_week_has_a_limit(world: World, percent: float | None, goes: bool) -> None:
    number = world.add()
    world.week = percent
    assert world.shown().halt is (None if goes else Halt.WEEK)
    world.tend()
    assert bool(world.history(number)) is goes


def test_after_the_week_began_anew_it_goes_on(world: World) -> None:
    number = world.add()
    world.week = 99
    world.tend()
    world.later(timedelta(days=2).total_seconds())
    world.tend()
    assert world.history(number) == [What.DELIVERED]


def test_after_hours_nothing_goes_out(world: World) -> None:
    number = world.add()
    world.tend()
    world.dispatching.rest("hafen")
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN]
    assert world.letters() == ()
    world.later(3600)
    world.tend()
    assert (len(world.history(number)), world.shown().halt) == (2, Halt.RESTING)
    # Ein zweiter Klick ändert nichts, auch nicht, seit wann.
    world.dispatching.rest("hafen")
    assert world.office.dispatch.resting == NOON
    world.dispatching.resume("hafen")
    world.tend()
    assert world.history(number)[-1] is What.DELIVERED


def test_a_board_nobody_can_write_to_stops_nothing_else(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_: object) -> bool:
        raise BoardError(sentence("source.silent"))

    world.add()
    monkeypatch.setattr(Delivering, "deliver", broken)
    with caplog.at_level(logging.WARNING):
        world.tend()
    assert "Board" in caplog.text


def test_nobody_gets_a_card_an_older_version_laid_aside(world: World) -> None:
    world.add()
    world.board.hand_over("hafen", None, "Der Greifer hält.", world.actor("a"))
    moved_out(world.folder)
    world.tend(times=2)
    assert world.letters() == ()
    with pytest.raises(NothingNextError):
        world.dispatching.give("a")


def test_as_long_as_nobody_could_read_the_board_nothing_goes_out(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.add()
    unread = replace(world.readings(), boards=None)
    monkeypatch.setattr(world, "readings", lambda: unread)
    world.restart()
    world.tend()
    with pytest.raises(NothingNextError):
        world.dispatching.give("a")
    assert world.letters() == ()


def test_an_office_without_a_card_is_left_alone(world: World) -> None:
    world.tend()
    assert world.shown().halt is None
    with pytest.raises(NothingNextError):
        world.dispatching.give("a")


# Der Schalter mitten darin


def test_switched_off_what_nobody_read_comes_back(world: World) -> None:
    number = world.add()
    world.tend()
    world.stale = True  # Im Stand steht noch „an“.
    world.dispatching.choose("hafen", lambda before: replace(before, on=False))
    assert not world.saved.dispatch.on
    assert world.letters() == ()
    world.tend(times=2)
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN]


def test_switched_off_without_a_letter_the_next_round_clears_up(world: World) -> None:
    """Das Programm endete, bevor es schrieb: Beim Ausschalten ist nichts zurückzuziehen."""
    number = world.add()
    world.tend()
    world.post.reports("k-a", letters=())
    world.restart()
    world.dispatching.choose("hafen", lambda before: replace(before, on=False))
    assert world.history(number) == [What.DELIVERED]
    world.later(121)
    world.tend()
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN]


def test_switched_off_what_was_read_stays(world: World) -> None:
    number = world.add()
    world.tend()
    world.reads()
    world.dispatching.choose("hafen", lambda before: replace(before, on=False))
    assert world.history(number) == [What.DELIVERED]


def test_switched_off_between_two_cards_the_second_stays(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.comes("b")
    first, second = world.add(), world.add()
    world.stale = True
    write = world.commands.write

    def then_off(person: str, text: str) -> str:
        letter = write(person, text)
        world.dispatching._chosen["hafen"] = (world.now, OfficeDispatch())  # pyright: ignore[reportPrivateUsage]
        return letter

    monkeypatch.setattr(world.commands, "write", then_off)
    world.tend(times=2)
    assert (world.history(first), world.history(second)) == ([What.DELIVERED], [])


def test_on_again_who_was_free_gets_it_after_all(world: World) -> None:
    number = world.add()
    world.tend()
    for on in (False, True):
        world.dispatching.choose("hafen", lambda before, on=on: replace(before, on=on))
    world.tend()
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN, What.DELIVERED]
    assert len(world.letters()) == 1


def test_what_cannot_be_saved_does_not_count(world: World) -> None:
    number = world.add()
    world.full = True
    with pytest.raises(PermissionError):
        world.dispatching.choose("hafen", lambda before: replace(before, on=False))
    world.tend()
    assert world.history(number) == [What.DELIVERED]


def test_an_unknown_office_has_no_switch(world: World) -> None:
    with pytest.raises(UnknownOfficeError):
        world.dispatching.choose("werft", lambda before: before)


def test_a_broken_board_does_not_keep_the_switch_on(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise BoardError(sentence("source.silent"))

    monkeypatch.setattr(Delivering, "look", broken)
    world.dispatching.choose("hafen", lambda before: replace(before, on=False))
    assert not world.office.dispatch.on


# Neustart


def test_after_a_restart_nothing_goes_out_twice(world: World) -> None:
    number = world.add()
    world.tend()
    world.restart()
    world.tend(times=2)
    assert (len(world.letters()), world.history(number)) == (1, [What.DELIVERED])
    # Auch danach weiß es noch, welche Nachricht dazugehört.
    world.dispatching.choose("hafen", lambda before: replace(before, on=False))
    assert (world.letters(), world.history(number)[-1]) == ((), What.WITHDRAWN)


def test_ended_before_the_letter_the_card_goes_out_later(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = world.add()

    class Ended(BaseException):
        pass

    def end(*_: object) -> str:
        raise Ended

    with monkeypatch.context() as patched:
        patched.setattr(world.commands, "write", end)
        with suppress(Ended):
            world.tend()
    world.restart()
    world.tend()
    assert (world.letters(), world.history(number)) == ((), [What.DELIVERED])
    world.later(120)
    world.tend()
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN]


# Liegen geblieben


def leaves(world: World, who: str = "a") -> None:
    """Liest, sagt etwas und tut nichts damit."""
    world.tend()
    world.reads(who)
    world.later(5)
    world.works(who)
    world.later(5)
    world.is_free(who)
    world.later(120)
    world.tend()


def test_a_card_nobody_has_read_yet_does_not_go_to_a_second(world: World) -> None:
    """Sie hat sie abgeholt und steht still. Läuft sie weiter, liest sie sie."""
    number = world.add()
    world.tend()
    world.reads()
    world.set("a", untouched=(world.letters()[0].id,))
    world.comes("b")
    world.later(600)
    world.tend()
    assert (world.history(number), world.letters("b")) == ([What.DELIVERED], ())
    # Jetzt hatte sie ihren Zug und tat nichts damit.
    world.set("a", untouched=())
    world.is_free()
    world.later(120)
    world.tend()
    assert What.LEFT in world.history(number)


def test_left_twice_it_goes_to_the_lead(world: World) -> None:
    world.comes("l", "Leitung")
    number = world.add()
    leaves(world)
    assert world.history(number)[:2] == [What.DELIVERED, What.LEFT]
    leaves(world)
    world.tend(times=2)
    assert world.history(number).count(What.LEFT) == 2
    assert world.board.card("hafen", number).card.meant_for == Meant("Leitung")
    assert (len(world.letters()), len(world.letters("l"))) == (2, 1)


def test_what_the_lead_leaves_twice_waits_for_the_user(world: World) -> None:
    world.set("a", role="Leitung")
    number = world.add(role="Leitung")
    leaves(world)
    leaves(world)
    world.tend()
    assert world.history(number).count(What.DELIVERED) == 2
    member = world.member()
    assert member.next_card
    # Von Hand geht es noch, also darf dort nicht stehen, dass sie gleich kommt.
    assert (member.next_card.number, member.comes_alone) == (number, False)
    assert world.dispatching.give("a") == number


def test_what_was_left_too_often_does_not_block_the_others(world: World) -> None:
    world.set("a", role="Leitung")
    number = world.add(role="Leitung", priority=Priority.HIGH)
    leaves(world)
    leaves(world)
    other = world.add("Boje", role="Leitung", priority=Priority.LOW)
    member = world.member()
    assert member.next_card
    assert (member.next_card.number, member.comes_alone) == (other, True)
    world.tend()
    assert (world.history(other), world.history(number)[-1]) == ([What.DELIVERED], What.LEFT)


def test_who_does_not_fetch_it_loses_it_and_gets_no_other(world: World) -> None:
    number, other = world.add(), world.add()
    world.tend()
    world.later(120)
    world.tend(times=3)
    assert (world.letters(), world.history(number)) == ((), [What.DELIVERED, What.WITHDRAWN])
    assert world.history(other) == []
    assert (world.member().next_card is not None, world.member().comes_alone) == (True, False)
    world.later(1)
    world.is_free()  # Sie hat inzwischen etwas getan.
    world.later(10)
    assert world.member().comes_alone
    world.tend()
    assert world.history(number)[-1] is What.DELIVERED


def test_who_is_stopped_finds_nothing_new(world: World) -> None:
    number = world.add()
    world.tend()
    world.set("a", pause=Pause.STOPPED, condition=Condition.ON_HOLD)
    world.tend()
    assert (world.letters(), world.history(number)[-1]) == ((), What.WITHDRAWN)
    world.set("a", pause=None, condition=Condition.FREE)
    world.tend()
    assert world.history(number)[-1] is What.DELIVERED


@pytest.mark.parametrize("read", [True, False])
@pytest.mark.parametrize("known", [True, False])
def test_who_left_the_office_does_not_keep_it(world: World, read: bool, known: bool) -> None:
    world.comes("b", since=NOON - timedelta(seconds=5))
    number = world.add()
    world.tend()
    if read:
        world.reads()
    if known:
        world.set("a", condition=Condition.AWAY)
    else:
        del world.staff["a"]
    world.later(60)
    world.tend()
    assert world.history(number) == [What.DELIVERED]
    world.later(60)
    world.tend(times=2)
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN, What.DELIVERED]
    assert len(world.letters("b")) == 1


def test_who_works_on_it_is_left_alone(world: World) -> None:
    number = world.add()
    world.tend()
    world.works()
    world.later(600)
    world.tend()  # Ein Schritt dauert noch, dann holt der Hook sie ab.
    world.reads()
    world.later(600)
    world.tend()
    assert world.history(number) == [What.DELIVERED]


def test_when_the_folder_is_locked_it_is_taken_back_later(world: World) -> None:
    number = world.add()
    world.tend()
    world.later(120)
    world.post.broken.add("k-a")
    world.tend()
    assert world.history(number) == [What.DELIVERED]
    world.post.broken.clear()
    world.tend()
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN]


def test_a_letter_that_cannot_be_written_brings_the_card_back(world: World) -> None:
    number = world.add()
    world.post.broken.add("k-a")
    world.tend(times=3)
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN]


@pytest.mark.parametrize("trouble", [*Trouble])
def test_whose_start_failed_in_the_window_leaves_the_card(world: World, trouble: Trouble) -> None:
    """Auch solange das Fenster mit dem Fehler offen ist (ADR 0083). Wer nur gefragt wird, ob dem
    Ordner zu trauen ist, behält sie."""
    number = world.add()
    world.set("a", condition=Condition.AWAY)
    world.comes("neu", mailbox=None, condition=Condition.WAITING_FOR_USER)
    delivering = Delivering(BoardFile(world.folder), world.clock)
    me = world.actor("neu")
    assert delivering.deliver("hafen", number, me, (me,))
    world.set("neu", terminal=Terminal("k-neu", True, world.now, trouble))
    world.tend()
    # Was noch fehlt, kommt vielleicht nur langsam.
    assert (world.history(number)[-1] is What.WITHDRAWN) == (trouble is Trouble.FAILED)
    world.later(300)
    world.tend()
    gone = [] if trouble is Trouble.SILENT else [What.WITHDRAWN]
    assert world.history(number) == [What.DELIVERED, *gone]


def test_the_user_can_take_the_letter_back(world: World) -> None:
    number = world.add()
    world.tend()
    [letter] = world.letters()
    world.dispatching.withdrawn("a", "eine andere")
    assert world.history(number) == [What.DELIVERED]
    world.commands.withdraw("a", letter.id)
    world.dispatching.withdrawn("a", letter.id)
    world.tend()
    assert world.history(number) == [What.DELIVERED, What.WITHDRAWN]


def test_somebody_took_it_in_between(world: World) -> None:
    """Der Stand ist einen Augenblick alt: Es gilt, was am Board steht."""
    number = world.add()
    world.while_reading = lambda: world.board.take("hafen", number, Actor("b", "b", "Spiel"))
    world.tend()
    assert world.letters() == ()
    world.while_reading = lambda: None


# Wer prüft


def checked(world: World) -> tuple[CheckStage, tuple[str, ...], bool, bool]:
    [check] = world.shown().checks
    return check.stage, check.names, check.tester_built, check.busy


def test_the_examiner_gets_nothing_by_itself_and_not_by_the_button(world: World) -> None:
    world.set("a", role="Tester")
    world.comes("p", "Prüfer")
    number = world.to_check()  # Der Tester hat selbst daran gebaut.
    report = world.add("Bericht", role=None)
    meant_before(BoardFile(world.folder), report, Meant("Prüfer"))
    world.tend(times=3)
    assert (world.letters("p"), world.history(number)[-1]) == ((), What.SUBMITTED)
    assert world.member("p").next_card is None
    with pytest.raises(NothingNextError):
        world.dispatching.give("p")
    assert checked(world) == (CheckStage.NOBODY, (), True, False)
    world.comes("i", "Industrie")
    assert checked(world) == (CheckStage.WAITS, ("i",), True, False)
    world.tend()
    assert checked(world) == (CheckStage.CHECKS, ("i",), True, False)
    assert len(world.letters("i")) == 1


def meant_for(world: World, number: int) -> Meant | None:
    return world.board.card("hafen", number).card.meant_for


@pytest.mark.parametrize("on", [True, False])
def test_who_becomes_the_examiner_leaves_the_cards_to_the_lead(world: World, on: bool) -> None:
    """Auch, wenn das Büro Karten nicht von selbst zustellt."""
    world.set_dispatch(on=on)
    world.set("a", condition=Condition.WORKING)
    first = world.add("Kran", role=None, meant_for=Meant("a", "a"))
    waits = world.add(role=None, texts=Texts("Steg", needs=(first,)), meant_for=Meant("a", "a"))
    held = world.add("Boje", role=None, meant_for=Meant("a", "a"))
    world.board.take("hafen", held, world.actor("a"))
    others = world.add("Tor", role=None, meant_for=Meant("b", "b"))
    world.comes("b", condition=Condition.WORKING)
    world.tend()
    assert [meant_for(world, each) for each in (first, waits)] == [Meant("a", "a")] * 2
    world.set("a", role="Prüfer")
    assert world.dispatching.tend()
    assert not world.dispatching.tend()  # Nur einmal steht es im Verlauf.
    for number in (first, waits):
        assert meant_for(world, number) is None
        last = world.board.card("hafen", number).entries[-1]
        assert (last.what, last.who, last.text) == (What.ASSIGNED, THE_OFFICE, "")
    assert meant_for(world, others) == Meant("b", "b")
    # Woran er gerade sitzt, bleibt bei ihm, bis er es zurückgibt.
    assert meant_for(world, held) == Meant("a", "a")
    world.board.give_back("hafen", held, world.actor("a"))
    world.tend()
    assert meant_for(world, held) is None
    world.board.assign("hafen", first, Meant("Spiel"), USER)
    world.board.take("hafen", first, world.actor("b"))


def test_a_card_from_before_for_an_examiner_with_a_name_of_their_own(world: World) -> None:
    world.comes("p", "Prüfer", name="Kai")
    number = world.add(role=None, meant_for=Meant("Kai", "p"))
    gone = world.add(role=None, meant_for=Meant("Prüfer (Hafen)", "p-weg"))
    world.tend(times=2)
    assert [meant_for(world, each) for each in (number, gone)] == [None, None]
    assert world.letters("p") == ()
    world.board.assign("hafen", number, Meant("Spiel"), USER)
    world.tend()
    assert f" {number} " in world.letters()[0].text


def test_who_is_only_called_like_the_examiner_gets_the_card(world: World) -> None:
    world.set("a", name="Prüfer (Hafen)")
    number = world.add(role=None, meant_for=Meant("Prüfer (Hafen)", "a"))
    world.tend()
    assert meant_for(world, number) == Meant("Prüfer (Hafen)", "a")
    assert f" {number} " in world.letters()[0].text


def test_a_card_that_is_out_comes_back_first(world: World) -> None:
    """Sonst läse er die Nachricht zu einer Karte, die schon jemand anderes hat."""
    number = world.add(role=None, meant_for=Meant("a", "a"))
    world.tend()
    world.set("a", role="Prüfer")
    delivering = Delivering(BoardFile(world.folder), lambda: world.now)
    assert not delivering.to_nobody("hafen", number, "a")
    world.tend()
    assert meant_for(world, number) == Meant("a", "a")
    world.later(120)  # So lange liest er sie nicht.
    world.tend(times=2)
    assert (world.letters(), meant_for(world, number)) == ((), None)
    for gone in (number, number + 1):  # Inzwischen anders verteilt oder nicht mehr da.
        assert not delivering.to_nobody("hafen", gone, "a")


def test_it_waits_for_the_tester_though_others_are_free(world: World) -> None:
    world.comes("t", "Tester", condition=Condition.WORKING)
    world.comes("g", "Grafik")
    number = world.to_check()
    world.tend(times=2)
    assert world.history(number)[-1] is What.SUBMITTED
    assert checked(world) == (CheckStage.WAITS, ("t",), False, True)
    world.set("t", condition=Condition.FREE)
    assert checked(world) == (CheckStage.WAITS, ("t",), False, False)
    world.tend()
    assert checked(world) == (CheckStage.CHECKS, ("t",), False, False)
    assert world.letters("g") == ()


def test_whom_the_user_spares_gets_nothing_to_check(world: World) -> None:
    world.comes("g", "Grafik")
    world.to_check()
    world.dispatching.change("hafen", lambda office: with_checking(office, "Grafik", on=False))
    world.tend()
    assert world.letters("g") == ()
    assert checked(world) == (CheckStage.NOBODY, (), False, False)
    with pytest.raises(NothingNextError):
        world.dispatching.give("g")
    world.dispatching.change("hafen", lambda office: with_checking(office, "grafik", on=True))
    world.tend()
    assert len(world.letters("g")) == 1


def sent_to_the_tester(world: World) -> int:
    world.comes("t", "Tester")
    number = world.to_check()
    world.tend()
    assert len(world.letters("t")) == 1
    return number


def test_a_verdict_before_they_read_it_takes_the_letter_back(world: World) -> None:
    number = sent_to_the_tester(world)
    world.board.approve("hafen", number, USER)
    world.tend(times=3)
    assert world.letters("t") == ()
    assert world.history(number)[-2:] == [What.APPROVED, What.WITHDRAWN]
    assert world.member("t").delivered is None


@pytest.mark.parametrize("by_user", [True, False])
def test_a_verdict_after_they_read_it_is_told_once(world: World, by_user: bool) -> None:
    number = sent_to_the_tester(world)
    world.reads("t")
    world.works("t")
    by = USER if by_user else Actor("x", "Mia", "Grafik")
    world.board.reopen("hafen", number, by, "Das Tor klemmt")
    world.tend(times=3)
    [_, told] = world.letters("t")
    who = "der Nutzer" if by_user else "Mia"
    assert told.text == f"Karte {number} musst du nicht mehr prüfen: {who} hat schon geurteilt."
    assert told.quiet  # Dafür wacht niemand auf.
    history = world.history(number)
    assert history[history.index(What.REOPENED) + 1 :].count(What.SPARED) == 1


def test_their_own_verdict_needs_no_word(world: World) -> None:
    number = sent_to_the_tester(world)
    world.reads("t")
    world.board.approve("hafen", number, world.actor("t"))
    world.tend()
    assert (len(world.letters("t")), world.history(number)[-1]) == (1, What.APPROVED)


def test_after_a_restart_the_unread_letter_still_goes(world: World) -> None:
    number = sent_to_the_tester(world)
    world.board.approve("hafen", number, USER)
    world.restart()
    world.tend()
    assert (world.letters("t"), world.history(number)[-1]) == ((), What.WITHDRAWN)


def test_without_a_letter_it_is_only_settled(world: World) -> None:
    number = sent_to_the_tester(world)
    world.board.approve("hafen", number, USER)
    world.post.reports("k-t", letters=())
    world.restart()
    world.tend()
    assert (world.letters("t"), world.history(number)[-1]) == ((), What.WITHDRAWN)


def test_who_took_the_letter_back_by_hand_hears_nothing(world: World) -> None:
    number = sent_to_the_tester(world)
    [letter] = world.letters("t")
    world.board.approve("hafen", number, USER)
    world.commands.withdraw("t", letter.id)
    world.dispatching.withdrawn("t", letter.id)
    world.tend()
    assert (world.letters("t"), world.history(number)[-1]) == ((), What.WITHDRAWN)


@pytest.mark.parametrize("gone", ["weg", "fort", "lange her"])
def test_who_left_or_a_verdict_of_long_ago_stays_quiet(world: World, gone: str) -> None:
    number = sent_to_the_tester(world)
    world.reads("t")
    world.board.approve("hafen", number, USER)
    if gone == "weg":
        world.set("t", condition=Condition.AWAY)
    elif gone == "fort":
        del world.staff["t"]
    else:
        world.later(3600)
    world.tend(times=2)
    assert (len(world.letters("t")), world.history(number)[-1]) == (1, What.APPROVED)


def test_while_the_folder_is_locked_it_tries_again(world: World) -> None:
    number = sent_to_the_tester(world)
    world.board.approve("hafen", number, USER)
    world.post.broken.add("k-t")
    world.tend()
    assert world.history(number)[-1] is What.APPROVED
    world.post.broken.clear()
    world.reads("t")
    hint, world.commands.hint = world.commands.hint, _locked  # pyright: ignore[reportAttributeAccessIssue]
    world.tend()
    assert (len(world.letters("t")), world.history(number)[-1]) == (1, What.APPROVED)
    world.commands.hint = hint  # pyright: ignore[reportAttributeAccessIssue]
    world.tend()
    assert (len(world.letters("t")), world.history(number)[-1]) == (2, What.SPARED)


def _locked(*_: object) -> str:
    raise PermissionError


def test_a_locked_board_does_not_say_it_twice(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = sent_to_the_tester(world)
    world.reads("t")
    world.board.approve("hafen", number, USER)

    def locked(*_: object, **__: object) -> bool:
        raise BoardError(sentence("cards.file_busy", file="board.db"))

    with monkeypatch.context() as patched:
        patched.setattr(Delivering, "recalled", locked)
        world.tend(times=3)
    world.tend(times=2)
    assert (len(world.letters("t")), world.history(number)[-1]) == (2, What.SPARED)


# Der Knopf


def test_the_button_gives_the_next_card_though_it_is_off(world: World) -> None:
    world.set_dispatch(on=False)
    world.week = 100
    number = world.add()
    card = world.member().next_card
    assert card
    assert (card.number, card.title, card.checking) == (number, "Kran", False)
    assert world.dispatching.give("a") == number
    assert len(world.letters()) == 1
    assert world.member().next_card is None
    with pytest.raises(NotFreeError):
        world.dispatching.give("a")


def test_the_button_says_why_not(world: World) -> None:
    world.add(role="Grafik")
    with pytest.raises(NothingNextError):
        world.dispatching.give("a")
    with pytest.raises(UnknownPersonError):
        world.dispatching.give("niemand")


def test_two_clicks_give_one_card(world: World) -> None:
    world.set_dispatch(on=False)
    number = world.add()
    readings = world.readings()
    world.dispatching._readings = lambda: readings  # pyright: ignore[reportPrivateUsage]
    world.dispatching.give("a")
    with pytest.raises(NothingNextError):
        world.dispatching.give("a")
    assert (len(world.letters()), world.history(number)) == (1, [What.DELIVERED])


# Was vom Zusammenführen zurückkommt


def returned(world: World) -> int:
    """Eine Karte, die `a` gebaut hat und die sich nicht zusammenführen ließ."""
    number = world.to_check()
    world.board.move("hafen", number, Column.DONE, USER)
    [landing] = world.board.landing.look("hafen").waiting
    assert world.board.landing.bounce("hafen", landing, "Hol main herein.", Meant("Spiel"))
    return number


def merges_alone(world: World, **dispatch: Any) -> None:
    world.office = replace(world.office, merging=OfficeMerging("make", alone=True))
    world.set_dispatch(**dispatch)


def test_what_would_not_merge_goes_back_even_if_nothing_else_goes_out(world: World) -> None:
    merges_alone(world, on=False)

    def before(_person: str, _number: int) -> Sentence:
        return first_step(CatchUp("kran", "main", 40))

    world.dispatching._before = before  # pyright: ignore[reportPrivateUsage]
    world.comes("b", since=LONG_AGO - timedelta(hours=1))
    other, number = world.add("Boje"), returned(world)
    world.tend(times=3)
    [letter] = world.letters()
    assert letter.text.startswith(f"Zurück an dich: Karte {number} „Kran“, vom Büro zugestellt.")
    assert "\n\nHol main herein.\n\nNimm sie mit `nehmen`" in letter.text
    assert "erster Schritt" not in letter.text  # Das sagt schon der Grund.
    assert (world.letters("b"), world.history(other)) == ((), [])
    # Auch nach einem Neustart ist zu erkennen, dass die Nachricht zu dieser Karte gehört.
    world.restart()
    world.later(130)
    world.tend()
    assert world.history(number)[-1] is What.WITHDRAWN


@pytest.mark.parametrize("why", ["feierabend", "ruht", "aus", "voll", "woche"])
def test_but_not_against_the_limits(world: World, why: str) -> None:
    merges_alone(world, on=False)
    number = returned(world)
    before = world.history(number)
    if why == "feierabend":
        world.office = replace(world.office, evening=Evening(NOON, home=False, told={}))
    elif why == "ruht":
        world.set_dispatch(resting=NOON)
    elif why == "aus":
        world.office = replace(world.office, merging=OfficeMerging("make"))
    elif why == "voll":
        world.set_dispatch(at_once=1)
        world.comes("b", "Grafik", condition=Condition.WORKING)
    else:
        world.week = 95
    world.tend(times=2)
    assert (world.letters(), world.history(number)) == ((), before)


def test_if_the_builder_is_gone_somebody_with_the_role_gets_it(world: World) -> None:
    merges_alone(world, on=True)
    world.comes("b")
    number = returned(world)
    world.set("a", condition=Condition.AWAY)
    world.tend()
    assert f" {number} " in world.letters("b")[0].text


def reopened(world: World, number: int) -> None:
    """Der Tester findet etwas, und `a` bessert nach."""
    world.board.move("hafen", number, Column.NEXT, world.actor("t"), reason="Er kippt.")
    submitted(world, number)


def submitted(world: World, number: int) -> None:
    world.board.take("hafen", number, world.actor("a"))
    world.board.submit("hafen", number, world.actor("a"))


def bounced(world: World, number: int, to: str) -> None:
    """Der Tester sagt „gut“, und dann lässt sie sich nicht zusammenführen."""
    world.board.move("hafen", number, Column.DONE, world.actor("t"))
    [landing] = world.board.landing.look("hafen").waiting
    assert world.board.landing.bounce("hafen", landing, "Hol main herein.", Meant(to))


def test_what_the_check_found_before_the_good_does_not_count(world: World) -> None:
    """Zweimal wieder offen, dann „gut“: Es ist trotzdem ihr erster Fehlschlag."""
    merges_alone(world, on=False)
    world.comes("t", "Tester")
    world.comes("l", "Leitung")
    number = world.to_check()
    for _ in range(2):
        reopened(world, number)
    bounced(world, number, "Spiel")
    world.tend(times=2)
    [letter] = world.letters()
    assert letter.text.startswith(f"Zurück an dich: Karte {number} ")
    assert (world.letters("l"), world.history(number)[-1]) == ((), What.DELIVERED)


@pytest.mark.parametrize("on", [False, True])
def test_the_second_time_the_lead_hears_of_it_whatever_the_check_found(
    world: World, on: bool
) -> None:
    merges_alone(world, on=False)
    world.comes("t", "Tester")
    world.comes("l", "Leitung")
    number = world.to_check()
    reopened(world, number)
    bounced(world, number, "Spiel")
    submitted(world, number)
    reopened(world, number)
    bounced(world, number, "Leitung")
    world.set_dispatch(on=on)
    world.tend(times=2)
    [letter] = world.letters("l")
    assert f" {number} " in letter.text
    assert "Hol main herein." in letter.text
    assert world.letters() == ()


def test_left_lying_twice_it_goes_to_the_lead_too(world: World) -> None:
    merges_alone(world, on=False)
    number = returned(world)
    for _ in range(2):
        world.tend()
        world.reads()
        world.later(1)
        world.is_free()
        world.later(130)
        world.tend()
    world.tend()
    assert world.board.card("hafen", number).card.meant_for == Meant("Leitung")
