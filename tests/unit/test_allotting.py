"""Wie das Büro die Plätze vergibt: aus seinem Stand, seinen Einstellungen und mit einem Wecken."""

import asyncio
import logging
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from officorama.board.domain.card import Priority
from officorama.board.domain.tally import CardInBrief, Tally
from officorama.buero.adapters.demo_slots import DemoSlots
from officorama.buero.application.allotting import Allotting, load_bounds, slot_limits
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.commands import Commands
from officorama.buero.domain.heavy import Weight, heavier, proposed
from officorama.buero.domain.known_settings import LOAD_FULL, LOAD_LASTS, SLOTS
from officorama.buero.domain.readings import (
    Condition,
    Load,
    Machine,
    NamedLoad,
    Office,
    Pause,
    Person,
    Program,
    Usage,
)
from officorama.buero.domain.settings import UnfitValueError
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.domain.strain import Bounds
from officorama.buero.ports.settings import SettingsMemory
from officorama.buero.ports.sources import SourceError
from officorama.plaetze.adapters.line_file import NAME, LineFile
from officorama.plaetze.application.granting import Granting
from officorama.plaetze.domain.line import Line, Request, Run, Scene, Waiting
from officorama.shared.language import Language
from officorama.steuerung.application.steering import Steering
from tests.unit.language import german, said
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.slots import asked

MACHINE = Machine(10, 1000, 32_000, 0, 0, 12_000)


class Chosen:
    """Was der Nutzer einstellte. Mehr fragt das Vergeben nicht."""

    def __init__(self, **values: object) -> None:
        self.values = values

    def chosen(self, setting: object) -> object:
        return self.values.get({SLOTS: "slots", LOAD_FULL: "full", LOAD_LASTS: "lasts"}[setting])  # pyright: ignore[reportArgumentType]


def settings(**values: object) -> SettingsMemory:
    return Chosen(**values)  # pyright: ignore[reportReturnType]


class House:
    """Ein Büro mit Spiel und Grafik, in dem Blender einen Platz hat."""

    def __init__(self, folder: Path) -> None:
        self.post = FakeMailboxes()
        self.people = [self.comes("spiel"), self.comes("grafik")]
        self.runs: tuple[Run, ...] = ()
        self.rows: tuple[NamedLoad, ...] = ()
        self.cards: tuple[CardInBrief, ...] = ()
        self.office = Office("hafen", "Hafen", "D:/Hafen", language=Language.GERMAN)
        self.now = NOON
        self.store = LineFile(folder)
        self.chosen = settings(slots=("Blender: 1",))
        steering = Steering(self.post, FakeEnclosures(), lambda: self.now, lambda: "geheim")
        self.allotting = Allotting(
            Granting(self.store),
            self.chosen,
            Commands(steering, lambda: (self.office,), lambda: tuple(self.people)),
            self.readings,
            lambda: self.now,
        )

    def comes(self, name: str) -> Person:
        self.post.reports(f"k-{name}", session=f"s-{name}")
        return person(name, sessions=(f"s-{name}",), mailbox=f"k-{name}", steerable=True)

    def change(self, name: str, **values: object) -> None:
        self.people = [
            replace(each, **values) if each.id == name else each  # pyright: ignore[reportArgumentType]
            for each in self.people
        ]

    def readings(self) -> Readings:
        boards = {"hafen": Tally(0, {}, 0, 0, running=self.cards)}
        return Readings(
            (self.office,),
            tuple(self.people),
            Usage(MACHINE, self.rows, heavy=self.runs),
            boards=boards,
        )

    def wants(self, *names: str) -> None:
        with self.store.changing() as sheet:
            for number, name in enumerate(names):
                sheet.put(asked(number, name, leaves=True))

    def round(self) -> list[str]:
        """Wen das Büro in dieser Runde weckte."""
        before = {box: len(self.post.boxes[box].letters) for box in self.post.boxes}
        self.allotting.tend()
        return [
            box.removeprefix("k-")
            for box, count in before.items()
            if len(self.post.boxes[box].letters) > count
        ]

    def waiting(self) -> list[str]:
        return [each.person for line in self.allotting.lines() for each in line.waiting]


@pytest.fixture
def house(tmp_path: Path) -> House:
    return House(tmp_path)


def test_whoever_is_next_is_woken_in_the_language_of_her_office(house: House) -> None:
    house.runs = (Run("Blender", NOON, "s-grafik"),)
    house.wants("spiel")
    assert (house.round(), house.waiting()) == ([], ["spiel"])
    house.runs = ()
    house.office = replace(house.office, language=Language.ENGLISH)
    assert house.round() == ["spiel"]
    [letter] = house.post.boxes["k-spiel"].letters
    assert letter.text.startswith("It is your turn: a slot for Blender is free.")
    assert house.round() == []


def test_the_program_of_her_session_uses_her_slot(house: House) -> None:
    house.wants("spiel")
    house.round()
    house.runs = (Run("Blender", NOON + timedelta(seconds=1), "s-spiel"),)
    house.round()
    assert house.allotting.lines() == (Line("Blender", 1, 1),)
    house.runs = ()
    house.round()
    assert house.allotting.lines() == (Line("Blender", 1, 0),)


@pytest.mark.parametrize(
    ("priority", "first"),
    [(Priority.URGENT, "grafik"), (Priority.NORMAL, "spiel"), (Priority.LOW, "spiel")],
)
def test_the_card_decides_who_goes_first(house: House, priority: Priority, first: str) -> None:
    house.cards = (
        CardInBrief(1, "Kran", "spiel"),
        CardInBrief(2, "Farben", "grafik", priority=priority),
    )
    house.runs = (Run("Blender", NOON),)
    house.wants("spiel", "grafik")
    house.round()
    assert house.waiting()[0] == first


def test_hold_for_everyone_gives_out_nothing(house: House) -> None:
    for name in ("spiel", "grafik"):
        house.change(name, pause=Pause.STOPPED)
    house.people.append(person("fremd"))  # Wen das Büro nicht steuern kann, steht nie auf Hold.
    house.wants("fremd")
    assert (house.round(), house.waiting()) == ([], ["fremd"])
    house.change("grafik", pause=None)
    house.round()
    assert house.waiting() == []


def test_whoever_went_home_no_longer_waits(house: House) -> None:
    house.runs = (Run("Blender", NOON),)
    house.wants("spiel", "grafik")
    house.change("spiel", condition=Condition.AWAY)
    house.round()
    assert house.waiting() == ["grafik"]


def test_if_waking_fails_it_tries_again(house: House) -> None:
    house.post.broken.add("k-spiel")
    house.wants("spiel")
    assert house.round() == []
    house.post.broken.clear()
    assert house.round() == ["spiel"]


def test_without_a_choice_godot_keeps_its_two_slots() -> None:
    assert slot_limits(settings()) == {"Godot": 2}
    assert slot_limits(settings(slots=())) == {}
    assert load_bounds(settings()) == Bounds(90, timedelta(seconds=60))
    assert load_bounds(settings(full=80, lasts=30)) == Bounds(80, timedelta(seconds=30))


def test_a_limit_is_kept_as_it_counts() -> None:
    assert SLOTS.kind.check(["blender.exe=2", "", "godot: 1"]) == ("Blender: 2", "Godot: 1")
    with pytest.raises(UnfitValueError) as refused:
        SLOTS.kind.check(["Blender"])
    assert "ist keine Grenze" in said(refused.value.why)


# Der Vorschlag


def heavy(name: str, ram: int, vram: int = 0, many: int = 1) -> Program:
    return Program(name, many, 5, ram * many, 0, vram * many)


def row(session: str | None, *programs: Program) -> NamedLoad:
    return NamedLoad("x", Load(0, 0, 0, 0, programs), session)


def test_the_office_proposes_what_it_saw_running(house: House) -> None:
    assert house.allotting.proposal() is None
    house.rows = (
        row("s-spiel", heavy("Blender", 9000), heavy("Substance", 4000, 5000, many=2)),
        row("s-grafik", heavy("Claude", 3000), heavy("Node", 2000), heavy("Krita", 300)),
        row(None, heavy("Firefox", 6000), heavy("Godot", 2000)),
    )
    house.allotting.tend()
    house.rows = ()
    house.allotting.tend()
    proposal = house.allotting.proposal()
    assert proposal
    assert german(proposal) == (
        "Lief schon und hat noch keine Grenze, ein Vorschlag: Substance: 1, Godot: 4"
    )


def test_the_proposal_fits_into_the_computer() -> None:
    weights = heavier({"Blender": Weight(3000, 4000)}, [row("s", heavy("Blender", 5000, 1000))])
    assert weights == {"Blender": Weight(5000, 4000)}
    assert proposed(weights, {}, MACHINE) == {"Blender": 2}
    assert proposed(weights, {}, replace(MACHINE, vram_total_mb=0)) == {"Blender": 4}
    assert proposed(weights, {}, replace(MACHINE, ram_total_mb=4000)) == {"Blender": 1}
    assert proposed(weights, {}, None) == {}


# Im laufenden Gebäude


def test_the_building_gives_out_slots_and_shows_who_waits(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world = FakeWorld()
    world.people.answer = (person("spiel"), person("grafik"))
    store = LineFile(tmp_path)
    sources = replace(
        world.sources(), slots=Granting(store), settings=settings(slots=("Blender: 1",))
    )

    def put(*requests: Request) -> None:
        with store.changing() as sheet:
            for each in requests:
                sheet.put(each)

    def waiting(building: Building) -> dict[str, int]:
        [office] = building.state().offices
        return {each.person.id: each.waits.rank for each in office.members if each.waits}

    async def until(building: Building, expected: dict[str, int]) -> None:
        while waiting(building) != expected:
            await asyncio.sleep(0.005)

    async def main() -> None:
        pace = Pace(publish=0.005, dispatch=0.005, heartbeat=60, first_reading=5, stalled=60)
        building = Building(sources, lambda: NOON, pace)
        async with asyncio.timeout(20), building.open():
            put(asked(1, "spiel"), asked(2, "grafik"))
            await until(building, {"grafik": 1})
            # Ohne Messung weiß es nicht, was läuft, und vergibt nichts.
            world.usage.answer = SourceError("weg")
            await asyncio.sleep(0.05)
            put(asked(3, "grafik", program="Krita"))
            await asyncio.sleep(0.05)
            with store.changing() as sheet:
                found = sheet.find("003")
            assert found
            assert found.stand == "gefragt"
            world.usage.answer = Usage()
            (tmp_path / NAME).unlink()
            (tmp_path / NAME).mkdir()
            await asyncio.sleep(0.05)
            (tmp_path / NAME).rmdir()
            put(asked(4, "grafik"), asked(5, "spiel"))
            await until(building, {"spiel": 1})

    with caplog.at_level(logging.ERROR):
        asyncio.run(main())
    told = [each.message for each in caplog.records if "Plätze" in each.message]
    assert told == ["Das Vergeben der Plätze setzt aus"]


def test_the_state_knows_who_waits_for_what() -> None:
    line = Line("Blender", 1, 1, (Waiting("Blender", "p1", 1), Waiting("Blender", "", 2)))
    state = assemble(
        NOON,
        Readings((Office("hafen", "Hafen", ""),), (person("p1"), person("p2")), slots=(line,)),
        (),
    )
    [office] = state.offices
    assert [each.waits and each.waits.rank for each in office.members] == [1, None]
    assert state.slots == (line,)


def test_the_demo_wakes_nobody() -> None:
    slots = DemoSlots(lambda: (Line("Blender", 2),))
    assert slots.lines() == (Line("Blender", 2),)
    assert slots.tend(Scene(), NOON) == ()
    slots.told(asked(1, "spiel"))
