"""Der ganze Weg in der Vorführung: bitten, warten, ablösen. Die Uhr stellt der Test."""

import pytest

from officorama.buero.adapters.demo_post import STEP
from officorama.buero.application.commands import Commands
from officorama.buero.application.relieving import Relieving
from officorama.buero.application.starting import Starting
from officorama.buero.domain.events import Arrival
from officorama.buero.domain.readings import Condition, Desk, Relief
from officorama.buero.domain.relieving import NotReadyError, Progress, Stage
from officorama.buero.domain.starting import choices
from officorama.buero.domain.state import Member, Readings, State, assemble
from officorama.buero.ports.roles import UnknownPersonError
from officorama.steuerung.domain.models import PRESET, ModelChoice
from tests.unit.language import german
from tests.unit.test_demo_starts import DAY, HARBOUR, Demo

GAME, LEAD, FAST = "mondhafen-spiel", "mondhafen-leitung", "mondhafen-performance"
FRESH = "mondhafen-neu-1"
CRANE = HARBOUR + "\\.claude\\worktrees\\kran"
TEXT = "Schreib bitte deine Übergabe."


class Day(Demo):
    def __post_init__(self) -> None:
        super().__post_init__()
        sources = self.sources
        assert sources.reliefs
        self.reliefs = sources.reliefs
        self.starting = Starting(
            sources.starts,
            lambda: sources.offices.read().value,
            lambda: sources.people.read().value,
            lambda: sources.teams.read().value,
            self.time,
        )
        commands = Commands(
            sources.controls,
            lambda: sources.offices.read().value,
            lambda: sources.people.read().value,
        )
        self.relieving = Relieving(self.reliefs, commands, self.starting, self.state, self.time)

    def state(self) -> State:
        sources = self.sources
        readings = Readings(
            offices=sources.offices.read().value,
            people=sources.people.read().value,
            teams=sources.teams.read().value,
            checkouts=sources.checkouts.read().value,
            boards=sources.boards.read().value,
        )
        return assemble(self.time(), readings, ())

    def members(self, second: float) -> dict[str, Member]:
        self.now = second
        self.state()  # Dabei kommt an, was der Nutzer schrieb.
        return {each.person.id: each for each in self.state().offices[0].members}

    def asks(self, person: str, second: float) -> None:
        """Bittet sie und wartet, bis die Nachricht da ist: Zugestellt wird beim Lesen."""
        self.members(second)
        self.relieving.ask(person, TEXT)
        self.members(second)
        self.members(second + STEP)

    def progress(self, person: str, second: float) -> Progress:
        found = self.members(second)[person].relief
        assert found
        return found


@pytest.fixture
def day() -> Day:
    return Day()


def test_the_old_one_hands_over_and_the_fresh_one_takes_the_desk(day: Day) -> None:
    before = day.members(10)[GAME].person
    assert (before.condition, before.desk, before.folder) == (Condition.WORKING, Desk.GAME, CRANE)
    day.relieving.ask(GAME, TEXT)
    waiting = day.progress(GAME, 11)
    assert german(waiting.missing[0]) == "Deine Nachricht ist noch nicht angekommen."
    assert day.progress(GAME, 14.5).stage is Stage.WAITING
    assert day.members(17)[GAME].person.sentence == "Schreibt die Übergabe"
    assert any("kran eine Änderung" in german(each) for each in day.progress(GAME, 17).missing)
    with pytest.raises(NotReadyError):
        day.relieving.start(GAME)
    done = day.members(23.5)[GAME]
    assert done.person.condition is Condition.FREE
    assert done.relief
    assert (done.relief.stage, done.relief.missing, done.relief.model) == (Stage.READY, (), PRESET)
    day.read()

    day.relieving.start(GAME)
    day.now = 25
    _, events = day.read()
    arrived = [each.person for each in events if isinstance(each, Arrival)]
    assert [each for each in arrived if each.startswith("mondhafen")] == [FRESH]
    people = day.members(25)
    old, fresh = people[GAME], people[FRESH].person
    assert (old.person.role, old.person.desk) == (None, Desk.FREE_1)
    assert (old.relief and old.relief.stage) == Stage.RELIEVED
    assert (fresh.role, fresh.desk, fresh.folder) == ("Coder", Desk.GAME, CRANE)
    assert day.members(28)[FRESH].person.sentence == "Liest die Übergabe"
    # Die alte tut nichts mehr, bis sie am Abend geht. Was sie noch vorhatte, macht die frische.
    for second in range(26, 164, 6):
        assert day.members(second)[GAME].person.condition is Condition.FREE
    assert day.members(165)[GAME].person.condition is Condition.AWAY


def test_somebody_free_gets_the_message_at_once(day: Day) -> None:
    day.asks(LEAD, 62)
    assert day.members(64)[LEAD].person.sentence == "Schreibt die Übergabe"
    assert day.progress(LEAD, 71).stage is Stage.READY


def test_the_fresh_one_runs_with_the_model_of_the_old_one(day: Day) -> None:
    day.asks(FAST, 30)
    model = day.progress(FAST, 48).model
    assert model == ModelChoice("sonnet", "medium")
    day.relieving.start(FAST)
    assert day.members(49)[FRESH].person.role == "Performance"


def test_cancelled_in_time_the_day_goes_on_as_written(day: Day) -> None:
    day.members(10)
    day.relieving.ask(GAME, TEXT)
    day.relieving.cancel(GAME)
    member = day.members(24)[GAME]
    assert (member.relief, member.person.sentence) == (None, "Baut den Greifer des Krans um")
    assert member.person.letters == ()


def test_whoever_is_asked_late_goes_home_in_time(day: Day) -> None:
    day.asks(GAME, 159)
    assert day.members(166)[GAME].person.condition is Condition.AWAY


def test_the_next_day_starts_afresh(day: Day) -> None:
    day.asks(GAME, 10)
    day.members(24)
    day.relieving.start(GAME)
    tomorrow = day.members(DAY + 24)
    assert FRESH not in tomorrow
    assert (tomorrow[GAME].relief, tomorrow[GAME].person.role) == (None, "Coder")


def test_a_relieved_session_that_left_can_be_resumed_with_its_role(day: Day) -> None:
    day.asks(GAME, 10)
    day.members(24)
    day.relieving.start(GAME)
    day.members(166)
    assert GAME in [each.id for each in choices(day.starts.earlier(HARBOUR), "Coder", ())]
    day.starting.resume(GAME, anyway=True)
    back = day.members(167)[GAME].person
    assert (back.role, back.relief) == ("Coder", None)


def test_a_given_role_ends_the_relief(day: Day) -> None:
    assert day.sources.roles
    day.members(10)
    day.reliefs.note_relief(GAME, Relief(day.time(), "1", "Coder", relieved=day.time()))
    assert day.members(10)[GAME].person.role is None
    day.sources.roles.give_role(GAME, None)  # Von selbst hat sie keine mehr.
    assert day.members(10)[GAME].person.role is None
    day.sources.roles.give_role(GAME, "Grafik")
    assert day.reliefs.relief(GAME) is None
    assert day.members(10)[GAME].person.role == "Grafik"
    with pytest.raises(UnknownPersonError):
        day.reliefs.relief("niemand")
