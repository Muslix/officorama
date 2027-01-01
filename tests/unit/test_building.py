"""Das laufende Gebäude mit Quellen, die ausfallen, hängen oder viel zu erzählen haben."""

import asyncio
import logging
import threading
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import aclosing
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import count

import pytest

from officorama.buero.application.building import BACKLOG, Building, Pace
from officorama.buero.domain.closing import UNKNOWN_CLOSING
from officorama.buero.domain.events import Arrival, Departure, Event
from officorama.buero.domain.readings import (
    Alert,
    Condition,
    Load,
    Machine,
    NamedLoad,
    Obstacle,
    Usage,
)
from officorama.buero.domain.state import SourceStatus, State
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import SourceError
from officorama.buero.ports.witness import Witness
from officorama.shared.language import Language, Say, sentence
from tests.unit.language import german, said
from tests.unit.offices import NOON, FakeWorld, person

QUICK = Pace(publish=0.005, heartbeat=60, first_reading=5, stalled=60)


def run(
    world: FakeWorld,
    check: Callable[[Building], Awaitable[None]],
    pace: Pace = QUICK,
    now: Callable[[], datetime] = lambda: NOON,
    witness: Witness | None = None,
    earlier: tuple[tuple[datetime, Usage], ...] = (),
) -> None:
    async def main() -> None:
        building = Building(replace(world.sources(), earlier=earlier), now, pace, witness)
        async with asyncio.timeout(20), building.open():
            await check(building)

    asyncio.run(main())


async def until(condition: Callable[[], bool]) -> None:
    while not condition():
        await asyncio.sleep(0.001)


def status(building: Building, name: str) -> SourceStatus:
    [found] = [source for source in building.state().sources if source.name == name]
    return found


def names(building: Building) -> list[str]:
    return [member.person.id for member in building.state().offices[0].members]


async def next_state(stream: AsyncGenerator[State | Event]) -> State:
    item = await anext(stream)
    assert isinstance(item, State)
    return item


def test_after_opening_every_source_has_been_read() -> None:
    async def check(building: Building) -> None:
        state = building.state()
        assert all(source.ok and source.last_good is None for source in state.sources)
        assert names(building) == ["p1"]
        assert state.closing.ready

    run(FakeWorld(), check)


def test_the_hour_of_load_grows_with_every_measurement_and_an_outage_leaves_a_gap() -> None:
    world = FakeWorld()
    time = [NOON]

    def measured(cpu: float) -> Usage:
        rows = (NamedLoad("Spiel", Load(cpu, 5, 0, 0), "p1"),)
        return Usage(Machine(cpu, 5, 32000, 0, 0, 0), rows)

    async def step(answer: Usage | SourceError, seconds: int) -> None:
        # Eine laufende Lesung hat noch die alte Antwort, zählt aber zu der Zeit, zu der sie fertig
        # ist. Darum steht die Uhr so lange, und bis sie gestellt ist, misst keine weitere.
        world.usage.answer = SourceError("Pause")
        await begun(1)
        time[0] = NOON + timedelta(seconds=seconds)
        world.usage.answer = answer
        await begun(2)

    async def begun(more: int) -> None:
        """So viele Lesungen haben neu begonnen, alle davor sind also fertig."""
        reads = world.usage.reads
        await until(lambda: world.usage.reads >= reads + more)

    async def check(building: Building) -> None:
        await step(measured(20), 60)
        await step(SourceError("antwortet nicht"), 120)
        await step(measured(40), 180)
        moments = building.load_hour()
        assert [(each.at, each.people["p1"].cpu) for each in moments] == [
            (NOON - timedelta(minutes=1), 5),
            (NOON, 10),
            (NOON + timedelta(minutes=1), 20),
            (NOON + timedelta(minutes=3), 40),
        ]

    world.usage.answer = measured(10)
    earlier = ((NOON - timedelta(minutes=1), measured(5)),)
    run(world, check, now=lambda: time[0], earlier=earlier)


def test_a_failing_source_keeps_its_last_value_and_the_others_go_on() -> None:
    world = FakeWorld()

    async def check(building: Building) -> None:
        world.usage.answer = SourceError("seit 3 min nichts lesbar")
        await until(lambda: not status(building, "Last").ok)
        assert status(building, "Last") == SourceStatus("Last", "seit 3 min nichts lesbar", NOON)

        world.people.answer = (person("p1"), person("p2"))
        await until(lambda: names(building) == ["p1", "p2"])
        world.people.answer = SourceError("Ordner fehlt")
        await until(lambda: not status(building, "Personen").ok)
        assert names(building) == ["p1", "p2"]

        world.people.answer = ()
        await until(lambda: status(building, "Personen").ok)
        assert names(building) == []

    run(world, check)


def test_without_people_nobody_gets_a_role() -> None:
    with pytest.raises(UnknownPersonError):
        Building(FakeWorld().sources(), lambda: NOON).give_role("p1", "Ton")


def test_a_source_can_be_readable_in_part() -> None:
    world = FakeWorld()
    world.teams.hint = "BRETT.md ist nicht lesbar"

    async def check(building: Building) -> None:
        assert status(building, "Team") == SourceStatus("Team", "BRETT.md ist nicht lesbar", NOON)

    run(world, check)


def test_an_unexpected_error_is_logged_once_and_shown(caplog: pytest.LogCaptureFixture) -> None:
    world = FakeWorld()
    world.alerts.answer = ZeroDivisionError("intern")

    async def check(building: Building) -> None:
        await until(lambda: world.alerts.reads > 5)
        assert said(status(building, "Warnungen").hint) == "unerwarteter Fehler (ZeroDivisionError)"

    with caplog.at_level(logging.ERROR):
        run(world, check)
    assert len(caplog.records) == 1


def test_the_light_for_going_home_never_stays_green_on_old_data() -> None:
    world = FakeWorld()

    async def check(building: Building) -> None:
        assert building.state().closing.ready
        world.checkouts.answer = SourceError("Git antwortet nicht")
        await until(lambda: not status(building, "Git").ok)
        assert building.state().closing == UNKNOWN_CLOSING
        assert not building.state().closing.ready

    run(world, check)


@pytest.mark.parametrize("name", ["offices", "people", "usage", "teams", "checkouts"])
def test_the_light_is_not_green_when_a_source_it_depends_on_fails(name: str) -> None:
    world = FakeWorld()

    async def check(building: Building) -> None:
        assert building.state().closing.ready
        getattr(world, name).answer = SourceError("nicht lesbar")
        await until(lambda: not building.state().closing.ready)
        assert building.state().closing == UNKNOWN_CLOSING

    run(world, check)


def test_the_light_is_not_green_before_everyone_has_been_seen() -> None:
    world = FakeWorld()
    release = threading.Event()
    world.people.before = lambda: release.wait(10)

    async def check(building: Building) -> None:
        try:
            await until(lambda: status(building, "Git").ok)
            assert said(status(building, "Personen").hint) == "noch nicht gelesen"
            assert building.state().closing == UNKNOWN_CLOSING
        finally:
            release.set()
        await until(lambda: building.state().closing.ready)

    run(world, check, Pace(publish=0.005, first_reading=0.02))


def test_limit_consumption_and_warnings_do_not_hold_the_light_back() -> None:
    world = FakeWorld()
    world.spending.answer = world.limits.answer = world.alerts.answer = SourceError("weg")

    async def check(building: Building) -> None:
        assert [source.name for source in building.state().sources if not source.ok] == [
            "Verbrauch",
            "Limit",
            "Warnungen",
        ]
        assert building.state().closing.ready

    run(world, check)


def test_known_obstacles_stay_when_part_of_the_check_fails() -> None:
    world = FakeWorld()
    world.people.answer = (person(condition=Condition.WORKING),)
    world.checkouts.hint = "ein Worktree ist nicht lesbar"
    known = Obstacle("hafen", "p1", sentence("closing.working", name="Sitzung p1"))

    async def check(building: Building) -> None:
        assert building.state().closing.obstacles == (known, *UNKNOWN_CLOSING.obstacles)

    run(world, check)


def test_a_hanging_source_delays_neither_the_start_nor_the_others() -> None:
    world = FakeWorld()
    release = threading.Event()
    world.limits.before = lambda: release.wait(60)

    async def check(building: Building) -> None:
        try:
            assert said(status(building, "Limit").hint) == "noch nicht gelesen"
            reads = world.people.reads
            await until(lambda: world.people.reads > reads)
            assert world.limits.reads == 1
        finally:
            release.set()
        await until(lambda: status(building, "Limit").ok)

    run(world, check, Pace(publish=0.005, first_reading=0.02, stalled=60))


def test_a_source_that_hangs_too_long_counts_as_failed_until_it_answers() -> None:
    world = FakeWorld()
    release = threading.Event()
    world.limits.before = lambda: release.wait(60)

    async def check(building: Building) -> None:
        try:
            await until(lambda: said(status(building, "Limit").hint) == "antwortet nicht")
            assert world.limits.reads == 1
        finally:
            release.set()
        await until(lambda: status(building, "Limit").ok)

    run(world, check, Pace(publish=0.005, first_reading=0.02, stalled=0.05))


def test_another_thread_sees_the_state_while_a_source_is_being_read() -> None:
    """Der Feierabend fragt danach, und Git braucht auf dem PC Sekunden."""
    world = FakeWorld()
    release = threading.Event()
    world.limits.before = lambda: release.wait(10)

    async def check(building: Building) -> None:
        try:
            state = await asyncio.to_thread(building.state)
            assert not all(source.ok for source in state.sources)
        finally:
            release.set()

    run(world, check, Pace(publish=0.005, first_reading=0.02))


def test_the_stream_starts_with_the_state_and_then_sends_changes_only() -> None:
    world = FakeWorld()

    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            first = await next_state(stream)
            assert len(first.offices[0].members) == 1
            await next_state(stream)  # die erste Veröffentlichung nach dem Verbinden
            waiting = asyncio.ensure_future(anext(stream))
            await asyncio.sleep(0.05)
            assert not waiting.done()
            world.people.answer = ()
            changed = await waiting
            assert isinstance(changed, State)
            assert changed.offices[0].members == ()

    run(world, check)


def test_a_source_readable_in_part_is_no_news_with_every_reading() -> None:
    world = FakeWorld()
    world.teams.hint = "BRETT.md ist nicht lesbar"
    readings = count()

    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            first = await next_state(stream)
            await next_state(stream)  # die erste Veröffentlichung nach dem Verbinden
            waiting = asyncio.ensure_future(anext(stream))
            await asyncio.sleep(0.05)
            assert building.state().sources != first.sources  # die Uhr läuft wirklich
            assert not waiting.done()
            world.teams.hint = "AUFGABEN.md ist nicht lesbar"
            changed = await waiting
            assert isinstance(changed, State)
            assert changed.sources[3].hint == "AUFGABEN.md ist nicht lesbar"

    run(world, check, now=lambda: NOON + timedelta(seconds=next(readings)))


def test_the_stream_recovers_from_values_it_cannot_put_together(
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = FakeWorld()
    good = Alert("w1", None, None, "Mehr als vier Sitzungen arbeiten zugleich.", NOON)
    without_zone = replace(good, since=NOON.replace(tzinfo=None))

    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            await next_state(stream)
            await next_state(stream)
            world.alerts.answer = (good, without_zone)
            await until(lambda: len(caplog.records) > 0)
            await asyncio.sleep(0.05)  # etwa zehn weitere Runden mit demselben Fehler
            world.alerts.answer = (good,)
            assert [notice.text for notice in (await next_state(stream)).for_you] == [good.text]
            world.alerts.answer = (without_zone, good)
            await until(lambda: len(caplog.records) > 1)

    with caplog.at_level(logging.ERROR):
        run(world, check)
    assert [record.getMessage() for record in caplog.records] == ["Der Strom setzt aus"] * 2


def test_the_state_comes_now_and_then_even_without_changes() -> None:
    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            for _ in range(4):
                await next_state(stream)

    run(FakeWorld(), check, Pace(publish=0.005, heartbeat=0.02))


def test_events_follow_the_state_they_belong_to_in_the_order_of_time() -> None:
    world = FakeWorld()
    leaves = Departure("hafen", NOON + timedelta(seconds=1), "p1")
    comes = Arrival("hafen", NOON, "p2")

    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            await next_state(stream)
            await next_state(stream)
            world.people.answer = (person("p2"),)
            world.people.events = [leaves, comes]
            seen: list[State | Event] = []
            while leaves not in seen:
                seen.append(await anext(stream))
            assert seen[-2:] == [comes, leaves]
            state = seen[-3]
            assert isinstance(state, State)
            assert [member.person.id for member in state.offices[0].members] == ["p2"]

    run(world, check)


def test_events_of_a_slow_reading_arrive_although_news_went_out_meanwhile() -> None:
    world = FakeWorld()
    comes = Arrival("hafen", NOON, "p1")
    reading, release = threading.Event(), threading.Event()

    def slow() -> None:
        reading.set()
        release.wait(10)

    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            await next_state(stream)
            world.people.before = slow
            try:
                await until(reading.is_set)
                world.people.events = [comes]
                for hint in ("eins", "zwei"):  # zwei Runden, während die Lesung noch läuft
                    world.teams.hint = hint
                    while (await next_state(stream)).sources[3].hint != hint:
                        pass
            finally:
                release.set()
            async with asyncio.timeout(5):
                while await anext(stream) != comes:
                    pass

    run(world, check)


def test_events_nobody_watched_are_not_sent_later() -> None:
    world = FakeWorld()
    world.people.events = [Arrival("hafen", NOON, "p1")]

    async def check(building: Building) -> None:
        await asyncio.sleep(0.3)
        async with aclosing(building.follow()) as stream:
            await next_state(stream)
            await next_state(stream)
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(anext(stream), 0.05)

    run(world, check)


def test_a_page_too_far_behind_is_disconnected() -> None:
    world = FakeWorld()
    crowd: list[Event] = [Arrival("hafen", NOON, str(number)) for number in range(BACKLOG + 1)]

    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            await next_state(stream)
            world.people.events = crowd
            await asyncio.sleep(0.3)
            assert [item async for item in stream] == []

    run(world, check)


def test_it_knows_whether_anybody_is_watching() -> None:
    async def check(building: Building) -> None:
        assert not building.watched
        async with aclosing(building.follow()) as stream:
            await next_state(stream)
            assert building.watched
        assert not building.watched

    run(FakeWorld(), check)


def test_dismissing_ends_every_stream() -> None:
    async def check(building: Building) -> None:
        async with aclosing(building.follow()) as stream:
            await next_state(stream)
            building.dismiss()
            assert [item async for item in stream] == []

    run(FakeWorld(), check)


class FakeWitness(Witness):
    interval = 0.001

    def __init__(self) -> None:
        self.events: list[Event] = []
        self.states: list[State] = []
        self.failure: Exception | None = None
        self.closed = 0
        self.say: Say = german

    def see(self, state: State, events: Sequence[Event], say: Say) -> None:
        if self.failure:
            raise self.failure
        self.say = say
        self.states.append(state)
        self.events += events

    def close(self) -> None:
        self.closed += 1


def test_the_witness_sees_everything_once_although_no_page_is_open() -> None:
    world, witness = FakeWorld(), FakeWitness()
    comes, leaves = Arrival("hafen", NOON, "p1"), Departure("hafen", NOON, "p1")

    async def check(building: Building) -> None:
        world.people.events = [comes]
        await until(lambda: comes in witness.events)
        world.people.events = [leaves]
        await until(lambda: leaves in witness.events)
        seen = len(witness.states)
        await until(lambda: len(witness.states) > seen + 3)
        assert status(building, "Verlauf").ok
        assert witness.closed == 0
        await building.speech.choose(Language.ENGLISH)

    run(world, check, witness=witness)
    assert witness.events == [comes, leaves]
    assert witness.say(sentence("overlap.worktree", worktree="kran")) == "the worktree kran"
    assert witness.closed == 1


def test_the_office_goes_on_when_nothing_can_be_written(caplog: pytest.LogCaptureFixture) -> None:
    world, witness = FakeWorld(), FakeWitness()

    async def check(building: Building) -> None:
        await until(lambda: building.state().sources[-1].name == "Verlauf")
        witness.failure = SourceError("verlauf.db lässt sich nicht schreiben")
        await until(lambda: not status(building, "Verlauf").ok)
        expected = SourceStatus("Verlauf", "verlauf.db lässt sich nicht schreiben", NOON)
        assert status(building, "Verlauf") == expected
        assert building.state().closing.ready  # Zum Feierabend braucht es das nicht.
        assert not caplog.records
        witness.failure = ZeroDivisionError("intern")
        broken = "unerwarteter Fehler (ZeroDivisionError)"
        await until(lambda: said(status(building, "Verlauf").hint) == broken)
        await asyncio.sleep(0.02)
        witness.failure = None
        await until(lambda: status(building, "Verlauf").ok)

    with caplog.at_level(logging.ERROR):
        run(world, check, witness=witness)
    assert [record.getMessage() for record in caplog.records] == ["Verlauf"]


def test_a_state_that_cannot_be_put_together_stops_the_record_only_for_now() -> None:
    world, witness = FakeWorld(), FakeWitness()
    good = Alert("w2", None, None, "Mehr als vier Sitzungen arbeiten zugleich.", NOON)
    without_zone = replace(good, since=NOON.replace(tzinfo=None))

    async def check(building: Building) -> None:
        del building
        await until(lambda: len(witness.states) > 0)
        world.alerts.answer = (good, without_zone)
        await asyncio.sleep(0.05)
        world.alerts.answer = (good,)
        seen = len(witness.states)
        await until(lambda: len(witness.states) > seen + 1)

    run(world, check, witness=witness)
