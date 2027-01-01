"""In der Vorführung lässt sich starten und fortsetzen wie am echten PC."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, replace

import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.application.founding import Founding
from officorama.buero.application.rolebook import RoleBook
from officorama.buero.application.starting import Starting
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.events import Arrival, Departure, Event
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Condition, Desk, Person
from officorama.buero.domain.spending import Consumption
from officorama.buero.domain.starting import CHOICE, choices
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.ports.sources import Sources
from officorama.buero.ports.starts import Starts
from officorama.shared.language import Language
from officorama.steuerung.domain.launch import NoWindowError, StillRunningError
from officorama.steuerung.domain.models import PRESET, ModelChoice
from officorama.team.domain.founding import Kind, suggested
from officorama.team.domain.team import Job
from tests.unit.offices import NOON

HARBOUR, CLUB = "D:\\Projekte\\Mondhafen", "D:\\Projekte\\Vereinsseite"
FERRY = "E:\\Basteln\\Fähre über den Süden"
DAY = 180


@dataclass
class Demo:
    """Die Vorführung mit einer Uhr, die der Test stellt."""

    now: float = 0

    def __post_init__(self) -> None:
        self.sources, self.time = demo(clock=lambda: self.now)

    @property
    def starts(self) -> Starts:
        assert self.sources.starts
        return self.sources.starts

    def read(self) -> tuple[dict[str, Person], tuple[Event, ...]]:
        reading = self.sources.people.read()
        return {person.id: person for person in reading.value}, reading.events


@pytest.fixture
def day() -> Demo:
    day = Demo()
    day.now = 75.5  # Der Tester ist gerade gegangen.
    day.read()
    return day


def test_somebody_new_comes_in_sits_down_and_can_be_steered(day: Demo) -> None:
    day.starts.start("mondhafen", HARBOUR, PRESET, "Prüfer (Mondhafen)")
    day.now = 76
    people, events = day.read()
    assert Arrival("mondhafen", day.time(), "mondhafen-neu-1") in events
    new = people["mondhafen-neu-1"]
    assert (new.name, new.role, new.desk) == ("Prüfer (Mondhafen)", "Prüfer", Desk.FREE_1)
    assert (new.condition, new.steerable) == (Condition.FREE, True)
    assert day.sources.controls
    assert new.id in day.sources.controls.everyone()
    day.sources.controls.write(new.id, "Guten Tag")
    assert new.id in {row.session for row in day.sources.usage.read().value.rows}
    assert day.read()[0][new.id].letters[0].delivered


def test_a_second_of_the_same_role_gets_a_free_desk(day: Demo) -> None:
    for _ in range(2):
        day.starts.start("mondhafen", HARBOUR, PRESET, "Spiel (Mondhafen)")
    day.now = 76
    people, _ = day.read()
    desks = {key: people[f"mondhafen-{key}"].desk for key in ("spiel", "neu-1", "neu-2")}
    assert desks == {"spiel": Desk.GAME, "neu-1": Desk.FREE_1, "neu-2": Desk.FREE_2}


def test_who_left_comes_back_and_goes_on_with_the_day(day: Demo) -> None:
    tester = "mondhafen-tester"
    assert day.read()[0][tester].condition is Condition.AWAY
    [first, *_] = choices(day.starts.earlier(HARBOUR), "Tester", day.starts.running())
    assert (first.id, first.title) == (tester, "Speichern und Laden prüfen")
    day.starts.start("mondhafen", HARBOUR, PRESET, "Tester (Mondhafen)", tester)
    with pytest.raises(StillRunningError):  # Ein zweiter Klick, bevor sie da ist.
        day.starts.start("mondhafen", HARBOUR, PRESET, "Tester (Mondhafen)", tester)
    day.now = 76
    people, _ = day.read()
    assert (people[tester].desk, people[tester].steerable) == (Desk.TESTER, True)
    assert people[tester].title == "Speichern und Laden prüfen"
    with pytest.raises(StillRunningError):
        day.starts.start("mondhafen", HARBOUR, PRESET, "Tester (Mondhafen)", tester)
    day.now = 95  # Im Drehbuch kommt sie bei 92. Sie ist aber schon da.
    people, events = day.read()
    assert people[tester].condition is not Condition.AWAY
    assert tester not in {event.person for event in events if isinstance(event, Arrival)}


def test_who_comes_back_keeps_what_they_spent_and_somebody_new_starts_at_nothing(day: Demo) -> None:
    def today() -> Mapping[str, Consumption]:
        return day.sources.spending.read().value.offices["mondhafen"].today.sessions

    before = today()["mondhafen-tester"]
    day.starts.start("mondhafen", HARBOUR, PRESET, "Tester (Mondhafen)", "mondhafen-tester")
    day.starts.start("mondhafen", HARBOUR, PRESET, "Prüfer (Mondhafen)")
    day.now = 76
    assert today()["mondhafen-tester"].weighted >= before.weighted > 0
    assert "mondhafen-neu-1" not in today()


def test_who_comes_back_runs_with_what_the_user_chose(day: Demo) -> None:
    def runs(person: str) -> tuple[str, str | None] | None:
        model = day.read()[0][person].model
        return (model.name, model.effort) if model else None

    tester = "mondhafen-tester"
    assert runs(tester) == ("claude-opus-5-6", "xhigh")
    day.starts.start(
        "mondhafen", HARBOUR, ModelChoice("claude-sonnet-4-6[1m]", "low"), None, tester
    )
    day.starts.start("mondhafen", HARBOUR, ModelChoice("haiku", "low"), "Prüfer (Mondhafen)")
    day.now = 76
    assert runs(tester) == ("claude-sonnet-4-6", "low")
    assert runs("mondhafen-neu-2") is None  # hat noch nichts geantwortet
    day.starts.start(
        "mondhafen", HARBOUR, ModelChoice("fable", "high"), "Bau (Mondhafen)", assignment="Los."
    )
    day.now = 80
    day.read()  # Jetzt kommt der Auftrag an, die Antwort etwas später.
    day.now = 85
    assert runs("mondhafen-neu-3") == ("claude-fable-5-2", "high")
    models = day.sources.spending.read().value.offices["mondhafen"].models
    assert set(models) == {"claude-opus-5-6", "claude-sonnet-5-6", "claude-sonnet-4-6"}


def test_the_choice_of_a_role_holds_in_the_demo_too(day: Demo) -> None:
    assert day.sources.attachments
    sonnet = ModelChoice("sonnet", "medium")
    day.sources.attachments.choose_model("mondhafen", "Spiel", sonnet)
    [harbour, club] = day.sources.offices.read().value
    assert [harbour.models.of(role) for role in ("Spiel", "Performance", "Leitung")] == [
        sonnet, sonnet, PRESET,
    ]  # fmt: skip
    assert club.models.of("Spiel") == PRESET


def test_an_earlier_talk_is_offered_until_it_goes_on(day: Demo) -> None:
    offered = choices(day.starts.earlier(HARBOUR), "Tester", ())
    assert len(offered) == CHOICE
    assert offered[1].title == "Nebel und Leuchtfeuer zusammen testen"
    assert [each.last for each in offered] == sorted((each.last for each in offered), reverse=True)
    day.starts.start("mondhafen", HARBOUR, PRESET, None, offered[1].id)
    day.now = 76
    people, _ = day.read()
    assert people[offered[1].id].title == offered[1].title
    assert offered[1].id not in {each.id for each in day.starts.earlier(HARBOUR)}


def test_everybody_goes_home_and_tomorrow_starts_afresh(day: Demo) -> None:
    day.starts.start("mondhafen", HARBOUR, PRESET, "Tester (Mondhafen)")
    day.now = DAY - 0.5
    people, events = day.read()
    assert people["mondhafen-neu-1"].condition is Condition.AWAY
    assert "mondhafen-neu-1" in {each.person for each in events if isinstance(each, Departure)}
    day.now = DAY + 80
    assert "mondhafen-neu-1" not in day.read()[0]


def test_a_new_office_gets_its_first_session(day: Demo) -> None:
    assert day.sources.attachments
    assert day.sources.roles
    office = day.sources.attachments.open(FERRY)
    assert list(day.starts.earlier(FERRY)) == []
    day.starts.start("faehre", FERRY, PRESET, "Leitung (Fähre über den Süden)")
    day.now = 76
    person = f"{office}-neu-1"
    assert day.read()[0][person].desk is Desk.LEAD
    day.sources.roles.give_role(person, "Spiel")
    assert day.read()[0][person].desk is Desk.GAME
    day.sources.attachments.close(office)
    assert person not in day.read()[0]
    with pytest.raises(UnknownOfficeError):
        day.starts.start("faehre", FERRY, PRESET, "Leitung")


def found(sources: Sources, crew: list[Job]) -> None:
    """„Team einrichten“ für die Vereinsseite."""
    assert sources.founder
    assert sources.board
    assert sources.attachments
    book = RoleBook(sources.board.roles, sources.attachments)
    offices = sources.offices.read().value
    teams = sources.teams.read().value
    founding = Founding(sources.founder, book, lambda: offices, lambda: teams, lambda: None)
    asyncio.run(founding.found("vereinsseite", crew, ()))


def test_after_founding_every_chosen_role_can_be_started() -> None:
    chosen = [*suggested(Language.GERMAN)[Kind.SOFTWARE], "Ton und Musik"]
    tasks = {role: f"macht, was {role} macht" for role in chosen}
    desks = [Desk.LEAD, Desk.GAME, Desk.ART, Desk.INDUSTRY, Desk.FREE_1, Desk.PERFORMANCE]
    day = Demo()
    sources = day.sources
    club = "vereinsseite"
    found(sources, [Job(*row) for row in tasks.items()])
    [office] = [each for each in sources.offices.read().value if each.id == club]

    def offers() -> dict[str, str]:
        team = sources.teams.read().value.get(club)
        return {offer.role: offer.does for offer in crew_of(office, team).offers()}

    assert offers() == tasks
    starting = Starting(
        sources.starts,
        lambda: (office,),
        lambda: (),
        lambda: sources.teams.read().value,
        lambda: NOON,
    )
    for role in chosen:
        starting.start(club, role)
    day.now = 1
    people, _ = day.read()
    new = [people[f"{club}-neu-{number}"] for number in range(1, len(chosen) + 1)]
    assert [(each.role, each.desk) for each in new] == list(zip(chosen, desks, strict=True))


def test_only_started_by_hand_two_share_a_window() -> None:
    day = Demo()
    day.now = 62
    assert day.starts.show("mondhafen-tester") is True
    assert day.starts.show("mondhafen-spiel") is False
    day.now = 155  # „Termine eintragen“ ist schon gegangen.
    assert day.starts.show("mondhafen-tester") is False
    with pytest.raises(NoWindowError):
        day.starts.show("vereinsseite-termine")


def test_standing_still_somebody_new_is_there_at_once() -> None:
    sources, _ = demo(standing_at=62)
    assert sources.starts
    sources.starts.start("verein", CLUB, PRESET, "Leitung (Vereinsseite)")
    people = {person.id: person for person in sources.people.read().value}
    assert people["vereinsseite-neu-1"].desk is Desk.LEAD


def test_the_command_for_the_board_is_made_up_too(day: Demo) -> None:
    assert day.starts.board_command("mondhafen", "mondhafen-tester", "0a-1", "Tester") == (
        'claude --resume 0a-1 --mcp-config "C:\\Officorama\\board\\mondhafen-tester.json"'
    )


def test_a_hidden_role_has_no_desk_even_if_somebody_had_it_today(day: Demo) -> None:
    floor, attachments = day.sources.floor, day.sources.attachments
    assert floor
    assert attachments
    people, _ = day.read()
    [tester] = [person for person in people.values() if person.role == "Tester"]
    assert tester.condition is Condition.AWAY
    before = floor.places()[tester.office]
    assert before["Tester"] is Desk.TESTER
    hidden = OfficeRoles(hidden=("Tester",))
    attachments.change(tester.office, lambda office: replace(office, roles=hidden))
    after = floor.places()[tester.office]
    assert after == {role: desk for role, desk in before.items() if role != "Tester"}


def test_the_room_of_the_club_follows_its_team() -> None:
    day = Demo()
    sources = day.sources
    assert sources.floor
    assert sources.attachments

    def club() -> dict[str, tuple[Desk | None, str | None]]:
        assert sources.floor
        readings = Readings(
            sources.offices.read().value,
            teams=sources.teams.read().value,
            places=sources.floor.places(),
        )
        [_, found] = assemble(NOON, readings, ()).offices
        return {role.offer.role: (role.desk, role.outfit) for role in found.roles}

    assert club()["Leitung"] == (Desk.LEAD, "leitung")
    crew = [Job(role, "arbeitet") for role in ("Leitung", "Programmierung", "Regatten", "Prüfer")]
    planned = sources.floor.places_for("vereinsseite", [job.role for job in crew])
    assert planned == {
        "Leitung": Desk.LEAD,
        "Programmierung": Desk.GAME,
        "Regatten": Desk.ART,
    }
    found(sources, crew)
    sources.attachments.choose_outfit("vereinsseite", "Regatten", Outfit.TEXTS)
    assert club() == {
        "Leitung": (Desk.LEAD, "leitung"),
        "Programmierung": (Desk.GAME, "programmierung"),
        "Regatten": (Desk.ART, "texte"),
        "Prüfer": (None, None),
    }
