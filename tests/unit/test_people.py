"""Die Quelle „Personen“ von der Sitzungsliste bis zum Stand, gespielt mit `tests/claude.py`."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path

import pytest

from officorama.buero.adapters.own_files import PeopleFile, PlacesFile
from officorama.buero.adapters.session_people import SessionPeople
from officorama.buero.application.staff import REMEMBERED, Staff
from officorama.buero.domain.crew import Change, OfficeRoles
from officorama.buero.domain.events import USER, Arrival, Departure, Event, Message
from officorama.buero.domain.offers import crews_of
from officorama.buero.domain.readings import (
    Activity,
    Checkout,
    Condition,
    Desk,
    Fresh,
    GodotPlaces,
    Load,
    Machine,
    NamedLoad,
    Office,
    Pause,
    Person,
    Relief,
    Usage,
)
from officorama.buero.domain.responsible import in_charge_for
from officorama.buero.domain.spending import Consumption, Former, OfficeSpending, Span, Spending
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.ports.roles import UnknownPersonError
from officorama.git.domain.repository import Repository
from officorama.shared.language import Language, Sentence
from officorama.shared.office import office_id
from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.adapters.transcript_files import TranscriptFiles
from officorama.sitzungen.application.following import Follower
from officorama.sitzungen.application.running import RunningSessions
from officorama.steuerung.application.backstage import Backstage
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.inquiry import Inquiry, Option, Question
from officorama.steuerung.domain.post import Asks, Letter
from officorama.steuerung.ports.terminals import Background
from officorama.team.domain.team import Job, Team
from tests.claude import BEGIN, PROJECT, FakeClaude, FakeSession
from tests.unit.language import german, said
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.terminals import FakeOrders, FakeTerminals

GAME = Office("spiel", "Mein Spiel", PROJECT)
WORKTREE = f"{PROJECT}\\.claude\\worktrees\\karte-7-steg"
SITE = Office("seite", "Vereinsseite", "D:\\Beispiel\\Vereinsseite")


class World:
    """Ein PC mit Claude-Sitzungen, denen ein Büro zusieht."""

    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.offices: Sequence[Office] = (GAME,)
        self.teams: dict[str, Team] = {}
        self.file = PeopleFile(home / "eigenes")
        self.places = PlacesFile(home / "eigenes")
        self.post = FakeMailboxes()
        self.orders, self.computer = FakeOrders(), FakeTerminals()
        self._ids = count(1)
        self.hint: str | Sentence | None = None
        self.events: tuple[Event, ...] = ()
        self.people: tuple[Person, ...] = ()
        self.open()

    def open(self) -> None:
        """Startet das Büro, auch noch einmal. Dann weiß es nur, was es gespeichert hat."""
        self.staff = Staff(self.file, self.places, self.claude.clock, lambda: f"p{next(self._ids)}")
        self._source = SessionPeople(
            RunningSessions(RegistryFiles(self.claude.registry), self.claude),
            Follower(
                TranscriptFiles(self.claude.projects, lambda path: path.open("rb")),
                self.claude.clock,
            ),
            self.staff,
            lambda: tuple(self.offices),
            Steering(self.post, FakeEnclosures(), self.claude.clock, lambda: "geheim"),
            lambda: self.teams,
            Backstage(self.orders, self.computer, self.claude.clock),
        )

    def look(self) -> dict[str, Person]:
        """Eine Sekunde später: alle Personen nach Namen."""
        self.claude.now += timedelta(seconds=1)
        reading = self._source.read()
        self.hint, self.events, self.people = reading.hint, reading.events, reading.value
        return {person.name: person for person in reading.value}

    def began(self) -> Mapping[str, datetime | None]:
        return self._source.began()


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


@pytest.fixture
def spiel(world: World) -> FakeSession:
    """Eine Sitzung, die schon da ist, wenn das Büro zusieht."""
    session = world.claude.session("s-1", "Spiel")
    session.user("Bau ein Tor")
    world.look()
    return session


def test_the_helpers_learn_since_when_each_session_runs(world: World, spiel: FakeSession) -> None:
    assert world.began() == {"s-1": BEGIN}
    spiel.quits()
    world.look()
    assert world.began() == {}


def test_a_running_session_is_a_person_at_the_desk_of_its_role(world: World) -> None:
    spiel = world.claude.session("s-1", "Spiel")
    spiel.user("Bau ein Tor")
    spiel.starts("t-1", "Edit", file_path="tor.gd")
    spiel.compacts(370_000)
    spiel.write(b'{"type":"ai-title","aiTitle":"Das Tor"}\n')
    person = world.look()["Spiel"]
    assert (person.office, person.role, person.desk) == ("spiel", "Spiel", Desk.GAME)
    assert (person.condition, person.activity) == (Condition.WORKING, Activity.WRITING)
    assert (said(person.sentence), person.title, person.compactions) == (
        "Ändert tor.gd",
        "Das Tor",
        1,
    )
    assert (person.since, person.steerable, person.sessions) == (BEGIN, False, ("s-1",))
    assert (world.events, world.hint) == ((), None)  # Sie war schon da, bevor wir zusahen.


def test_a_role_of_the_team_is_known_by_the_name_of_the_session(world: World) -> None:
    """So nennt das Büro, wen es startet: Die Rolle steht sofort da, auch eine eigene."""
    world.claude.session("s-1", "Ton und Musik (Mein Spiel)").user("Guten Tag")
    assert world.look()["Ton und Musik (Mein Spiel)"].role is None
    jobs = (Job("Ton und Musik", ""), Job("Bau; del", ""))
    world.teams = {
        "spiel": Team(jobs=jobs),
        "seite": Team(jobs=(Job("Licht", ""),)),
    }
    world.claude.session("s-2", "Licht").user("Guten Tag")
    people = world.look()
    assert people["Ton und Musik (Mein Spiel)"].role == "Ton und Musik"
    assert people["Licht"].role is None  # Die gibt es nur im anderen Büro.
    # Verschwindet die Zeile aus der Datei, bleibt jemand, wer er war.
    world.teams = {}
    assert world.look()["Ton und Musik (Mein Spiel)"].role == "Ton und Musik"


def test_a_renamed_role_goes_along_with_whoever_has_it(world: World, spiel: FakeSession) -> None:
    """Ihre Sitzung heißt weiter „Spiel“, und der Nutzer hat jemand anderem die Rolle gegeben."""
    world.claude.session("s-2", "Aufräumen").user("Guten Tag")
    world.staff.give_role(world.look()["Aufräumen"].id, "Spiel")
    world.look()
    spiel.quits()
    changed = (Change("Spiel", "Bau", "baut"),)
    own = (Job("Leitung", ""), Job("Bau", "baut"))
    world.offices = (replace(GAME, roles=OfficeRoles(own=own, changed=changed)),)
    people = world.look()
    assert {name: person.role for name, person in people.items()} == {
        "Spiel": "Bau",  # Auch wer schon weg ist.
        "Aufräumen": "Bau",
    }
    assert world.staff.last_held() == {"spiel": {"Bau": world.claude.now.date()}}
    world.open()  # Das weiß es auch nach einem Neustart.
    assert world.staff.last_held() == {}
    assert world.look()["Aufräumen"].role == "Bau"
    assert [person.role for person in world.file.load()] == ["Bau", "Bau"]


def test_times_are_those_of_the_clock_on_the_wall(world: World, spiel: FakeSession) -> None:
    """Claude Code schreibt UTC, die Seite zeigt die Uhrzeit so, wie sie im Stand steht."""
    at = "2026-12-28T09:00:01.500Z"
    spiel.input("Weiter", origin={"kind": "human"}, timestamp=at)
    spiel.starts("t-1", "Read", file_path="tor.gd")
    person = world.look()["Spiel"]
    [message] = world.events
    assert message.at.isoformat() == "2026-12-28T10:00:01.500000+01:00"
    assert person.since.utcoffset() == timedelta(hours=1)


def test_the_file_of_an_ended_session_never_becomes_a_person(world: World) -> None:
    old = world.claude.session("s-0", "Grafik")
    old.user("Mal ein Tor")
    old.quits()
    assert world.look() == {}
    world.claude.processes[old.pid] = 5  # Windows vergibt die Nummer an ein anderes Programm.
    assert world.look() == {}
    assert world.events == ()


def test_after_clear_it_is_the_same_person_at_the_same_desk(
    world: World, spiel: FakeSession
) -> None:
    before = world.look()["Spiel"]
    spiel.clears("s-2")
    after = world.look()["Spiel"]
    assert (after.id, after.role, after.desk) == (before.id, "Spiel", Desk.GAME)
    assert (after.sessions, after.condition) == (("s-1", "s-2"), Condition.FREE)
    assert world.events == ()
    spiel.clears("s-3")
    world.open()  # Auch wenn das Büro in diesem Augenblick nicht lief.
    again = world.look()["Spiel"]
    assert (again.id, again.desk) == (before.id, Desk.GAME)
    assert again.sessions == ("s-1", "s-2", "s-3")


def test_after_clear_the_role_from_the_old_conversation_stays(world: World) -> None:
    session = world.claude.session("s-1", "Weiter")
    session.user("Du bist die Leitung. Plane den Tag.")
    before = world.look()["Weiter"]
    assert (before.role, before.desk) == ("Leitung", Desk.LEAD)
    session.clears("s-2")
    after = world.look()["Weiter"]
    assert (after.id, after.role, after.desk) == (before.id, "Leitung", Desk.LEAD)
    session.user("Du bist jetzt frei. Du bist Grafik.")
    after = world.look()["Weiter"]
    assert (after.id, after.role, after.desk) == (before.id, "Grafik", Desk.ART)


def test_losing_the_name_with_clear_changes_nothing(world: World, spiel: FakeSession) -> None:
    before = world.look()["Spiel"]
    spiel.clears("0a1b2c3d-4e5f")
    spiel.register("idle", name=None)
    [after] = world.look().values()
    assert (after.id, after.name, after.role, after.desk) == (
        before.id, "0a1b2c3d", "Spiel", Desk.GAME,
    )  # fmt: skip


def test_the_first_name_after_clear_is_not_a_renaming(world: World, spiel: FakeSession) -> None:
    before = world.look()["Spiel"]
    spiel.clears("0a1b2c3d-4e5f")
    spiel.register("idle", name=None)
    world.look()
    spiel.renamed("Kran bauen")
    after = world.look()["Kran bauen"]
    assert (after.id, after.role, after.desk) == (before.id, "Spiel", Desk.GAME)
    spiel.renamed("Kleinkram")  # Jetzt hatte sie einen Namen, also ist es ein anderer.
    after = world.look()["Kleinkram"]
    assert (after.id, after.role, after.desk) == (before.id, None, Desk.GAME)


def test_the_context_has_the_clock_on_the_wall(world: World, spiel: FakeSession) -> None:
    text = {"type": "text", "text": "Hm"}
    spiel.answers(text, usage={"input_tokens": 5})
    context = world.look()["Spiel"].context
    assert context
    assert (context.tokens, context.warm_until) == (5, None)
    world.claude.now = world.claude.now.astimezone(UTC)
    spiel.answers(text, usage={"cache_creation_input_tokens": 9})
    world.claude.now = world.claude.now.astimezone(BEGIN.tzinfo)
    context = world.look()["Spiel"].context
    assert context
    assert context.warm_until
    assert context.warm_until.utcoffset() == timedelta(hours=1)


def test_everybody_we_know_still_owns_their_sessions(world: World, spiel: FakeSession) -> None:
    fresh = Staff(world.file, world.places, world.claude.clock, str)
    assert fresh.known() == {}  # Noch nicht gelesen.
    [person] = world.people
    spiel.clears("s-2")
    world.look()
    spiel.quits()
    world.look()
    former = Former(person.id, "Spiel", "Spiel")
    assert world.staff.known() == {"s-1": former, "s-2": former}


def test_whoever_the_office_starts_is_known_before_they_come(world: World) -> None:
    expected = world.staff.expect("s-9", "spiel", "Spiel (Mein Spiel)", "Spiel")
    assert [each.id for each in world.file.load()] == [expected]
    assert world.look() == {}  # Noch ist niemand da.
    world.claude.session("s-9", "Spiel (Mein Spiel)").user("Guten Tag")
    person = world.look()["Spiel (Mein Spiel)"]
    assert (person.id, person.role, person.desk) == (expected, "Spiel", Desk.GAME)


def test_whoever_comes_back_stays_who_they_were(world: World, spiel: FakeSession) -> None:
    [person] = world.people
    spiel.clears("s-2")
    world.look()
    for session in ("s-1", "s-2"):
        assert world.staff.expect(session, "seite", "Jemand", None) == person.id
    assert len(world.file.load()) == 1


def test_whoever_was_started_is_remembered_until_the_start_fails(world: World) -> None:
    assert world.staff.expected("spiel", "Spiel") is None
    person = world.staff.expect("s-9", "spiel", "Spiel (Mein Spiel)", "Spiel")
    began = world.staff.expected("spiel", "Spiel")
    assert began is not None
    # Auch ein Büro, das gerade erst wieder geöffnet wurde, weiß es noch.
    assert [each.expected for each in world.file.load()] == [began]
    assert world.staff.expected("seite", "Spiel") is None
    assert world.staff.expected("spiel", "Grafik") is None
    world.staff.expect_no_more(person)
    assert world.staff.expected("spiel", "Spiel") is None


def test_whoever_cannot_be_written_down_is_not_expected(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(_: object) -> None:
        raise OSError("voll")

    monkeypatch.setattr(world.file, "save", full)
    with pytest.raises(OSError, match="voll"):
        world.staff.expect("s-9", "spiel", "", None)
    assert world.staff.known() == {}


def test_load_places_and_consumption_survive_clear(world: World, spiel: FakeSession) -> None:
    spiel.clears("s-2")
    person = world.look()["Spiel"]
    usage = Usage(
        machine=Machine(9, 900, 1000, 0, 0, 0),
        # Die Last weiß noch nichts von `/clear`, oder ein Teil läuft unter der alten Kennung.
        rows=(
            NamedLoad("Spiel", Load(4, 400, 0, 0), "s-1"),
            NamedLoad("Spiel", Load(3, 300, 0, 0), "s-2"),
            NamedLoad("Fremd", Load(2, 200, 0, 0), "s-9"),
        ),
        godot={"spiel": GodotPlaces(("s-1", "s-9"))},
    )
    today = {"s-1": Consumption(5, 1, 1, 1, 1, 1, 1), "s-2": Consumption(7, 2, 1, 1, 1, 1)}
    spending = Spending({GAME.id: OfficeSpending(Span(BEGIN, today), Span(BEGIN))})
    readings = Readings((GAME,), (person,), usage, spending=spending)
    state = assemble(world.claude.now, readings, ())
    [member] = state.offices[0].members
    assert member.load
    assert (member.load.cpu, member.load.ram_mb) == (7, 700)
    assert member.consumption == Consumption(12, 3, 2, 2, 2, 2, 1)
    assert state.offices[0].godot.seats == (person.id, "s-9")
    assert [row.name for row in state.other_loads] == ["Fremd"]


def test_the_light_waits_for_helpers_and_commands_after_the_turn(
    world: World, spiel: FakeSession
) -> None:
    def reasons() -> list[str]:
        readings = Readings((GAME,), tuple(world.look().values()), checkouts={GAME.id: None})
        return [
            german(row.reason) for row in assemble(world.claude.now, readings, ()).closing.obstacles
        ]

    spiel.helper("a1").starts("h-1", "Read", file_path="tor.gd")
    spiel.finishes(helpers=1)
    spiel.register("idle")
    assert reasons() == ["Spiel arbeitet noch."]
    spiel.finishes()
    spiel.register("shell")
    assert reasons() == ["Spiel arbeitet noch."]
    spiel.register("idle")
    assert reasons() == []


def test_what_still_runs_in_the_background_is_known(world: World, spiel: FakeSession) -> None:
    def running() -> list[str]:
        [person] = world.look().values()
        return [said(each) for each in person.commands]

    def begins(call: str, task: str, what: str) -> None:
        spiel.starts(call, "Bash", command="x", description=what, run_in_background=True)
        spiel.ends(call, "läuft", toolUseResult={"backgroundTaskId": task})

    def over(task: str, how: str) -> str:
        return f"<task-id>{task}</task-id>\n<status>{how}</status>"

    for number, what in enumerate(("Tests", "Server", "Bauen", "Film", "Messen"), 1):
        begins(f"t-{number}", f"b{number}", what)
    assert running() == ["Tests", "Server", "Bauen", "Film", "Messen"]
    spiel.told(over("b1", "completed"))
    spiel.woken(over("b2", "failed"))
    spiel.starts("t-6", "TaskStop", task_id="b3")
    spiel.ends("t-6", "weg", toolUseResult={"task_id": "b3"})
    spiel.starts("t-7", "TaskOutput", task_id="b4")
    spiel.ends("t-7", over("b4", "killed"))
    spiel.told(over("b5", "running"))
    spiel.told(over("fremd", "completed"))
    assert running() == ["Messen"]
    # Ein Helfer räumt seine Befehle selbst weg; mit dem Prozess endet jeder.
    spiel.helper("a1").starts("h-1", "Bash", command="x", run_in_background=True)
    spiel.helper("a1").ends("h-1", "läuft", toolUseResult={"backgroundTaskId": "b9"})
    assert running() == ["Messen"]
    world.claude.now += timedelta(minutes=1)
    spiel.quits()
    world.look()
    spiel.resumes()
    assert running() == []


def unchecked(world: World, asked: datetime) -> list[str]:
    """Was die Ampel nach der nächsten Runde sagt, wenn Git zuletzt um `asked` sauber war."""
    checkouts = {GAME.id: Checkout(Repository(asked))}
    readings = Readings((GAME,), tuple(world.look().values()), checkouts=checkouts)
    return [
        german(row.reason) for row in assemble(world.claude.now, readings, ()).closing.obstacles
    ]


def test_a_look_at_git_before_the_command_ended_does_not_count(
    world: World, spiel: FakeSession
) -> None:
    spiel.finishes()
    spiel.register("shell")
    world.claude.now += timedelta(minutes=5)
    asked = world.claude.now
    assert unchecked(world, asked) == ["Spiel arbeitet noch."]
    spiel.register("idle")  # Der Befehl endet, einen neuen Zug gibt es nicht.
    assert unchecked(world, asked) == ["Ob Spiel alles gesichert hat, wird noch geprüft."]
    ended = world.claude.now
    assert unchecked(world, asked) == ["Ob Spiel alles gesichert hat, wird noch geprüft."]
    assert unchecked(world, ended) == []
    assert world.people[0].since == ended


def test_a_turn_between_two_looks_counts_too(world: World, spiel: FakeSession) -> None:
    spiel.finishes()
    spiel.register("idle")
    world.look()
    world.claude.now += timedelta(minutes=5)
    asked = world.claude.now
    assert unchecked(world, asked) == []
    spiel.user("Noch schnell das Tor")
    spiel.finishes()
    ended = world.claude.now
    assert unchecked(world, asked) == ["Ob Spiel alles gesichert hat, wird noch geprüft."]
    assert unchecked(world, ended) == []


def test_the_light_waits_for_everybody_on_hold(world: World, spiel: FakeSession) -> None:
    spiel.finishes()
    spiel.register("idle")
    world.post.reports("k-1", session="s-1", hold=BEGIN)
    # Der Zug ist zu Ende, aber die Hooks haben es noch nicht gemeldet.
    person = world.look()["Spiel"]
    assert (person.condition, person.pause) == (Condition.FREE, Pause.STOPPING)
    assert unchecked(world, world.claude.now) == ["Spiel steht auf Hold."]
    world.post.reports("k-1", free=True)
    assert unchecked(world, world.claude.now) == ["Spiel steht auf Hold."]
    assert world.people[0].condition is Condition.ON_HOLD
    world.post.reports("k-1", hold=None)
    asked = world.claude.now
    assert unchecked(world, asked) == ["Ob Spiel alles gesichert hat, wird noch geprüft."]
    assert unchecked(world, world.claude.now) == []


def test_renaming_changes_name_role_and_desk_but_not_the_person(
    world: World, spiel: FakeSession
) -> None:
    before = world.look()["Spiel"]
    spiel.renamed("Grafik")
    after = world.look()["Grafik"]
    assert (after.id, after.role, after.desk) == (before.id, "Grafik", Desk.ART)
    spiel.renamed("Kleinkram")
    after = world.look()["Kleinkram"]
    # Der Tisch gehört hier niemandem, also bleibt sie sitzen.
    assert (after.id, after.role, after.desk) == (before.id, None, Desk.ART)
    assert world.events == ()


def test_two_with_the_same_role_sit_at_two_desks(world: World, spiel: FakeSession) -> None:
    other = world.claude.session("s-2", "Spiel (Mein Spiel)")
    people = world.look()
    assert {name: (person.role, person.desk) for name, person in people.items()} == {
        "Spiel": ("Spiel", Desk.GAME),
        "Spiel (Mein Spiel)": ("Spiel", Desk.FREE_1),
    }
    world.claude.now += timedelta(seconds=5)
    spiel.quits()
    assert world.look()[other.name].desk is Desk.FREE_1


@pytest.mark.parametrize(
    "folder",
    [
        PROJECT.replace("E:", "e:").upper().replace("E:", "e:"),
        PROJECT + "\\game",
        PROJECT + "\\.claude\\worktrees\\tor",
    ],
)
def test_the_same_folder_in_other_letters_and_a_worktree_belong_to_the_office(
    world: World, folder: str
) -> None:
    world.claude.session("s-1", "Spiel", folder)
    assert world.look()["Spiel"].office == "spiel"


def test_moving_into_a_worktree_changes_only_the_folder(world: World, spiel: FakeSession) -> None:
    before = world.look()["Spiel"]
    assert before.folder == PROJECT
    worktree = PROJECT + "\\.claude\\worktrees\\tor"
    spiel.moves_to(worktree)
    spiel.register()
    assert world.look() == {"Spiel": replace(before, folder=worktree)}
    assert world.events == ()


@pytest.mark.parametrize("folder", [PROJECT + " 2", "E:\\Beispiel", "D:\\Beispiel\\Mein Spiel", ""])
def test_a_session_of_another_project_is_nobody_here(world: World, folder: str) -> None:
    world.claude.session("s-1", "Spiel", folder).user("Los")
    assert world.look() == {}


def test_everybody_belongs_to_exactly_one_office(world: World) -> None:
    world.offices = (GAME, SITE, Office("innen", "Werkzeug", PROJECT + "\\werkzeug"))
    world.claude.session("s-1", "Spiel")
    world.claude.session("s-2", "Seite", SITE.folder)
    world.claude.session("s-3", "Werkzeug", PROJECT + "\\werkzeug\\neu")
    people = world.look()
    assert {name: person.office for name, person in people.items()} == {
        "Spiel": "spiel",
        "Seite": "seite",
        "Werkzeug": "innen",
    }
    # Jedes Büro hat seine eigenen Tische.
    assert (people["Seite"].desk, people["Werkzeug"].desk) == (Desk.FREE_1, Desk.FREE_1)


def test_somebody_comes_works_and_goes(world: World, spiel: FakeSession) -> None:
    grafik = world.claude.session("s-2", "Grafik")
    grafik.user("Mal ein Tor")
    person = world.look()["Grafik"]
    begun = world.claude.now - timedelta(seconds=1)
    assert world.events == (
        Arrival("spiel", begun, person.id),
        Message("spiel", begun, USER, person.id, "Mal ein Tor"),
    )
    grafik.quits()
    gone = world.look()["Grafik"]
    assert world.events == (Departure("spiel", world.claude.now, person.id),)
    assert (gone.id, gone.condition, gone.activity, gone.desk) == (
        person.id, Condition.AWAY, Activity.NOTHING, Desk.ART,
    )  # fmt: skip
    assert (gone.sentence, gone.since) == ("", world.claude.now)
    assert world.look()["Grafik"] == gone
    assert world.events == ()
    grafik.resumes()
    back = world.look()["Grafik"]
    assert (back.id, back.condition, back.desk) == (person.id, Condition.FREE, Desk.ART)
    assert [type(event) for event in world.events] == [Arrival]


def test_the_model_is_known_once_this_process_has_answered(
    world: World, spiel: FakeSession
) -> None:
    usage = {"input_tokens": 5}
    assert world.look()["Spiel"].model is None
    spiel.answers({"type": "text", "text": "Fertig."}, usage=usage)
    model = world.look()["Spiel"].model
    assert model
    assert model.name == "claude-opus-5-6"
    spiel.quits()
    assert world.look()["Spiel"].model == model  # Damit lief sie zuletzt.
    world.claude.now += timedelta(seconds=5)
    spiel.resumes()
    # Vielleicht hat der Nutzer sie mit einem anderen fortgesetzt.
    assert world.look()["Spiel"].model is None
    world.claude.now += timedelta(seconds=5)
    spiel.answers({"type": "text", "text": "Weiter."}, model="claude-sonnet-5-6", usage=usage)
    model = world.look()["Spiel"].model
    assert model
    assert model.name == "claude-sonnet-5-6"


def test_whoever_left_yesterday_is_forgotten_at_the_desk_but_not_as_a_person(
    world: World, spiel: FakeSession
) -> None:
    before = world.look()["Spiel"]
    world.staff.give_role(before.id, "Ton")
    spiel.quits()  # noch bevor eine Runde die neue Rolle gesehen hat
    gone = world.look()["Spiel"]
    assert (gone.condition, gone.role, gone.desk) == (Condition.AWAY, "Ton", Desk.GAME)
    world.claude.now += timedelta(days=1)
    assert world.look() == {}
    spiel.resumes()
    back = world.look()["Spiel"]
    assert (back.id, back.role, back.desk) == (before.id, "Ton", Desk.ART)
    spiel.quits()
    world.claude.now += REMEMBERED + timedelta(days=2)
    world.look()  # Der PC hat so lange geschlafen: Erst jetzt fällt auf, dass sie weg ist.
    world.claude.now += timedelta(days=1)
    world.look()
    spiel.resumes()
    assert world.look()["Spiel"].id != before.id


@pytest.mark.parametrize("restarted", [False, True])
def test_somebody_who_is_away_gets_a_role_now_and_its_desk_on_return(
    world: World, spiel: FakeSession, restarted: bool
) -> None:
    grafik = world.claude.session("s-2", "Grafik")
    person = world.look()["Grafik"]
    grafik.quits()
    world.look()
    world.staff.give_role(person.id, "Leitung")
    for _ in range(2):
        gone = world.look()["Grafik"]
        assert (gone.condition, gone.role, gone.desk) == (Condition.AWAY, "Leitung", Desk.ART)
    if restarted:
        world.open()
    grafik.resumes()
    back = world.look()["Grafik"]
    assert (back.id, back.role, back.desk) == (person.id, "Leitung", Desk.LEAD)
    world.claude.session("s-3", "Grafik (Mein Spiel)")
    assert world.look()["Grafik (Mein Spiel)"].desk is Desk.ART


def test_the_choice_for_somebody_away_can_be_taken_back(world: World, spiel: FakeSession) -> None:
    person = world.look()["Spiel"]
    spiel.quits()
    world.look()
    world.staff.give_role(person.id, "Leitung")
    world.look()
    world.staff.give_role(person.id, None)
    assert world.look()["Spiel"].role == "Spiel"
    spiel.resumes()
    back = world.look()["Spiel"]
    assert (back.role, back.desk) == ("Spiel", Desk.GAME)


def test_the_role_of_every_talk_is_known_even_after_a_restart(
    world: World, spiel: FakeSession
) -> None:
    world.look()
    spiel.clears("s-2")
    world.look()
    spiel.quits()
    world.open()
    world.look()
    known = world.staff.known()
    assert {key: owner.role for key, owner in known.items()} == {"s-1": "Spiel", "s-2": "Spiel"}


def test_a_new_role_at_the_same_free_desk_does_not_move_later(
    world: World, spiel: FakeSession
) -> None:
    other = world.claude.session("s-2", "Nebenan")
    person = world.look()["Nebenan"]
    world.staff.give_role(person.id, "Spiel")  # Der Tisch „Spiel“ ist besetzt.
    assert world.look()["Nebenan"].desk is Desk.FREE_1
    spiel.quits()
    world.look()
    world.claude.now += timedelta(days=1)  # Jetzt ist er frei, aber sie sitzt schon.
    assert world.look()[other.name].desk is Desk.FREE_1


def test_a_desk_left_behind_goes_to_whoever_needs_it(world: World, spiel: FakeSession) -> None:
    before = world.look()["Spiel"]
    spiel.quits()
    world.claude.session("s-2", "Spiel (Mein Spiel)")
    people = world.look()
    # Im Stand steht sie noch einmal, damit die Seite zeigen kann, wer da geht.
    assert (people["Spiel"].condition, people["Spiel"].desk) == (Condition.AWAY, None)
    assert people["Spiel (Mein Spiel)"].desk is Desk.GAME
    assert Departure("spiel", world.claude.now, before.id) in world.events
    assert list(world.look()) == ["Spiel (Mein Spiel)"]


def test_after_a_restart_only_those_who_run_are_there(world: World, spiel: FakeSession) -> None:
    before = world.look()["Spiel"]
    world.claude.session("s-2", "Grafik")
    world.look()
    spiel.quits()
    world.open()
    assert list(world.look()) == ["Grafik"]
    assert world.events == ()
    spiel.resumes()
    assert world.look()["Spiel"].id == before.id


def test_whoever_returns_drives_nobody_from_the_desk(world: World, spiel: FakeSession) -> None:
    spiel.quits()
    world.open()  # Das Büro hat sie nicht gehen sehen, ihr Tisch gilt als frei.
    world.claude.session("s-2", "Spiel (Mein Spiel)")
    assert world.look()["Spiel (Mein Spiel)"].desk is Desk.GAME
    spiel.resumes()
    people = world.look()
    assert {name: person.desk for name, person in people.items()} == {
        "Spiel": Desk.FREE_1,
        "Spiel (Mein Spiel)": Desk.GAME,
    }


def test_messages_go_from_person_to_person(world: World, spiel: FakeSession) -> None:
    world.offices = (GAME, SITE)
    grafik = world.claude.session("s-2", "Grafik")
    seite = world.claude.session("s-3", "Seite", SITE.folder)
    people = world.look()
    spiel.clears("s-4")
    now = world.claude.now
    spiel.sends("n-1", "Grafik", "Das Tor ist fertig")
    spiel.sends("n-2", "*", "An alle")
    grafik.sends("n-3", "Seite", "Brauchst du ein Bild?")
    seite.user("Weiter")
    world.look()
    you = {name: person.id for name, person in people.items()}
    assert set(world.events) == {
        Message("spiel", now, you["Spiel"], you["Grafik"], "Das Tor ist fertig"),
        Message("spiel", now, you["Grafik"], you["Seite"], "Brauchst du ein Bild?"),
        Message("seite", now, USER, you["Seite"], "Weiter"),
    }


def test_a_message_reaches_somebody_who_is_away(world: World, spiel: FakeSession) -> None:
    """Abschnitt 2 der Spec: Dann legt der Absender einen Zettel auf den Tisch."""
    grafik = world.claude.session("s-2", "Grafik")
    people = world.look()
    you = {name: person.id for name, person in people.items()}
    grafik.quits()
    assert world.look()["Grafik"].condition is Condition.AWAY
    now = world.claude.now
    spiel.sends("n-1", " grafik ", "Das Tor ist fertig")
    # Wer auf eine Nachricht antwortet, nennt oft die Adresse. Die gibt es nicht mehr.
    spiel.sends("n-2", f"uds:{grafik.address}", "Schau es dir an")
    spiel.sends("n-3", "Grafik", {"type": "shutdown_request"})  # kein Text, also kein Zettel
    spiel.sends("n-4", "Spiel", "An mich selbst")
    spiel.sends("n-5", "Niemand", "Hallo?")
    world.look()
    assert world.events == (
        Message("spiel", now, you["Spiel"], you["Grafik"], "Das Tor ist fertig"),
        Message("spiel", now, you["Spiel"], you["Grafik"], "Schau es dir an"),
    )


def test_a_message_arrives_although_the_recipient_quits_in_the_same_second(
    world: World, spiel: FakeSession
) -> None:
    grafik = world.claude.session("s-2", "Grafik")
    you = {name: person.id for name, person in world.look().items()}
    now = world.claude.now
    spiel.sends("n-1", "Grafik", "Das Tor ist fertig")
    grafik.quits()
    world.look()
    assert set(world.events) == {
        Departure("spiel", world.claude.now, you["Grafik"]),
        Message("spiel", now, you["Spiel"], you["Grafik"], "Das Tor ist fertig"),
    }


def test_a_message_goes_nowhere_when_two_could_be_meant(world: World, spiel: FakeSession) -> None:
    first = world.claude.session("s-2", "Grafik")
    second = world.claude.session("s-3", "Grafik")
    world.look()
    first.quits()
    second.quits()
    world.look()
    spiel.sends("n-1", "Grafik", "Das Tor ist fertig")
    world.look()
    assert world.events == ()
    second.resumes()
    world.look()
    spiel.sends("n-2", "Grafik", "Das Tor ist fertig")  # Wer da ist, geht vor.
    world.look()
    [message] = world.events
    assert isinstance(message, Message)
    [there] = [person for person in world.people if person.id == message.recipient]
    assert there.sessions == ("s-3",)


def test_somebody_changes_the_office(world: World, spiel: FakeSession) -> None:
    world.offices = (GAME, SITE)
    before = world.look()["Spiel"]
    spiel.moves_to(SITE.folder)
    spiel.register()
    after = world.look()["Spiel"]
    assert (after.id, after.office, after.desk) == (before.id, "seite", Desk.GAME)
    now = world.claude.now
    assert world.events == (Departure("spiel", now, before.id), Arrival("seite", now, before.id))


def test_opening_and_closing_an_office_is_not_coming_and_going(
    world: World, spiel: FakeSession
) -> None:
    world.claude.session("s-2", "Seite", SITE.folder)
    world.offices = (GAME, SITE)
    assert set(world.look()) == {"Spiel", "Seite"}
    assert world.events == ()
    world.offices = (SITE,)
    assert set(world.look()) == {"Seite"}
    assert world.events == ()


def test_since_when_lasts_as_long_as_the_picture_stays_the_same(
    world: World, spiel: FakeSession
) -> None:
    spiel.register("waiting", waitingFor="input needed")
    since = world.look()["Spiel"].since
    spiel.register("waiting", waitingFor="input needed")  # nur `updatedAt` ist neu
    assert world.look()["Spiel"].since == since
    spiel.finishes()
    spiel.register("idle")
    assert world.look()["Spiel"].since > since


def test_the_choice_of_the_user_wins_and_survives_everything(
    world: World, spiel: FakeSession
) -> None:
    person = world.look()["Spiel"]
    world.staff.give_role(person.id, "grafik")
    chosen = world.look()["Spiel"]
    assert (chosen.role, chosen.desk) == ("Grafik", Desk.ART)
    spiel.clears("s-2")
    spiel.user("Du bist die Leitung")
    world.open()
    chosen = world.look()["Spiel"]
    assert (chosen.id, chosen.role, chosen.desk) == (person.id, "Grafik", Desk.ART)
    world.staff.give_role(person.id, None)
    assert world.look()["Spiel"].role == "Spiel"
    with pytest.raises(UnknownPersonError):
        world.staff.give_role("niemand", "Grafik")


def test_whoever_was_relieved_has_no_role_and_sits_elsewhere_even_after_a_restart(
    world: World, spiel: FakeSession
) -> None:
    person = world.look()["Spiel"]
    asked = Relief(world.claude.now, "1", "Spiel")
    world.staff.note_relief(person.id, asked)
    assert world.staff.relief(person.id) == asked
    shown = world.look()["Spiel"]
    assert (shown.relief, shown.role, shown.desk) == (asked, "Spiel", Desk.GAME)
    world.open()  # Mitten in der Übergabe.
    assert world.look()["Spiel"].relief == asked
    relieved = replace(asked, relieved=world.claude.now)
    world.staff.note_relief(person.id, relieved)
    world.open()  # Gleich nach dem Ablösen: Die Rolle kommt nicht zurück.
    shown = world.look()["Spiel"]
    assert (shown.id, shown.relief, shown.role) == (person.id, relieved, None)
    assert (shown.desk, shown.condition) == (Desk.FREE_1, Condition.WORKING)
    world.claude.session("s-2", "Spiel (Mein Spiel)").user("Du bist Spiel. Lies deine Übergabe")
    people = world.look()
    fresh = people["Spiel (Mein Spiel)"]
    assert (fresh.role, fresh.desk, people["Spiel"].desk) == ("Spiel", Desk.GAME, Desk.FREE_1)
    spiel.clears("s-3")  # Derselbe Prozess, also dieselbe Sitzung wie eben.
    assert world.look()["Spiel"].role is None
    with pytest.raises(UnknownPersonError):
        world.staff.relief("niemand")


def test_whoever_was_relieved_leaves_the_desk_even_if_the_team_is_not_read_yet(
    world: World,
) -> None:
    world.teams = {"spiel": crew("Leitung", "Ton")}
    world.claude.session("s-1", "Ton").user("Los")
    [person] = world.look().values()
    assert person.desk is Desk.GAME
    world.staff.note_relief(
        person.id, Relief(world.claude.now, "1", "Ton", relieved=world.claude.now)
    )
    world.open()
    world.teams = {}
    assert desks(world) == {"Ton": Desk.FREE_1}
    world.teams = {"spiel": crew("Leitung", "Ton")}
    world.claude.session("s-2", "Ton (Mein Spiel)").user("Los")
    assert desks(world) == {"Ton": Desk.FREE_1, "Ton (Mein Spiel)": Desk.GAME}


def test_a_role_renamed_during_a_relief_belongs_to_the_fresh_session(
    world: World, spiel: FakeSession
) -> None:
    person = world.look()["Spiel"]
    asked = Relief(world.claude.now, "1", "Spiel")
    world.staff.note_relief(person.id, asked)
    own, changed = (Job("Bau", ""), Job("Grafik", "")), (Change("Spiel", "Bau", ""),)
    world.offices = (replace(GAME, roles=OfficeRoles(own=own, changed=changed)),)
    shown = world.look()["Spiel"]
    assert (shown.role, shown.relief) == ("Bau", replace(asked, role="Bau"))
    relieved = replace(asked, role="Bau", relieved=world.claude.now)
    world.staff.note_relief(person.id, relieved)
    world.claude.session("s-2", "Bau (Mein Spiel)").user("Du bist Bau. Lies deine Übergabe")
    people = world.look()
    old, fresh = people["Spiel"], people["Bau (Mein Spiel)"]
    assert (old.role, old.own_role, fresh.role) == (None, "Bau", "Bau")
    assert in_charge_for(old, people.values()) == fresh


def test_a_relief_ends_when_the_user_gives_a_role_or_resumes_the_session(
    world: World, spiel: FakeSession
) -> None:
    person = world.look()["Spiel"]
    relieved = Relief(world.claude.now, "1", "Spiel", relieved=world.claude.now)
    world.staff.note_relief(person.id, relieved)
    world.look()
    world.staff.give_role(person.id, "Grafik")
    shown = world.look()["Spiel"]
    assert (shown.role, shown.relief) == ("Grafik", None)
    world.staff.note_relief(person.id, relieved)
    world.staff.give_role(person.id, None)  # Von selbst: „Spiel“ hat jetzt jemand anderes.
    shown = world.look()["Spiel"]
    assert (shown.role, shown.relief) == (None, relieved)
    spiel.quits()
    gone = world.look()["Spiel"]
    assert (gone.condition, gone.role, gone.own_role) == (Condition.AWAY, None, "Spiel")
    spiel.resumes()
    shown = world.look()["Spiel"]
    assert (shown.id, shown.role, shown.relief) == (person.id, "Spiel", None)


def test_whoever_was_emptied_stays_the_same_person_and_ends_the_relief(
    world: World, spiel: FakeSession
) -> None:
    before = world.look()["Spiel"]
    fresh = Fresh(world.claude.now, 14, world.claude.now, "s-1", "b-1", 210_000, 18)
    world.staff.note_relief(before.id, Relief(world.claude.now, "1", "Spiel"))
    world.staff.note_fresh(before.id, fresh)
    assert world.staff.fresh(before.id) == fresh
    world.open()  # Das Büro ist inzwischen neu gestartet.
    spiel.clears("s-2")
    shown = world.look()["Spiel"]
    assert (shown.id, shown.role, shown.desk) == (before.id, before.role, before.desk)
    assert (shown.sessions, shown.fresh, shown.relief) == (("s-1", "s-2"), fresh, None)
    with pytest.raises(UnknownPersonError):
        world.staff.note_fresh("niemand", fresh)


def test_back_in_the_old_conversation_nothing_was_emptied(world: World, spiel: FakeSession) -> None:
    person = world.look()["Spiel"]
    world.staff.note_fresh(person.id, Fresh(world.claude.now, 14, session="s-1"))
    spiel.clears("s-2")
    assert world.look()["Spiel"].fresh
    spiel.quits()
    world.look()
    spiel.id = "s-1"
    spiel.resumes()
    shown = world.look()["Spiel"]
    assert (shown.id, shown.sessions[-1], shown.fresh) == (person.id, "s-1", None)


def test_an_old_conversation_continued_by_somebody_else_makes_two_people(
    world: World, spiel: FakeSession
) -> None:
    before = world.look()["Spiel"]
    spiel.clears("s-2")
    other = world.claude.session("s-1", "Nebenan")
    people = world.look()
    assert (people["Spiel"].id, people["Spiel"].sessions) == (before.id, ("s-2",))
    assert people["Nebenan"].id != before.id
    assert people["Nebenan"].sessions == ("s-1",)
    # Dasselbe noch einmal, aber nun wechselt jemand im Terminal selbst zu dem alten Gespräch.
    other.quits()
    world.look()
    spiel.id = "s-1"
    spiel.name = "Nebenan"
    spiel.register()
    now_there = {p.id: p.condition for p in world.look().values()}
    assert now_there[people["Nebenan"].id] is Condition.WORKING
    assert Departure("spiel", world.claude.now, before.id) in world.events
    spiel.clears("s-3")
    assert world.look()["Nebenan"].sessions == ("s-1", "s-3")


def test_a_session_in_two_terminals_gets_its_messages(world: World, spiel: FakeSession) -> None:
    grafik = world.claude.session("s-2", "Grafik")
    grafik.resumes()
    people = world.look()
    spiel.sends("n-1", "Grafik", "Das Tor ist fertig")
    world.look()
    [message] = world.events
    assert isinstance(message, Message)
    assert message.recipient == people["Grafik"].id


def test_one_session_in_two_terminals_is_one_person(world: World, spiel: FakeSession) -> None:
    first = spiel.pid
    spiel.resumes()
    world.claude.now += timedelta(seconds=5)
    spiel.register("waiting", waitingFor="input needed")
    people = world.look()
    assert (len(people), people["Spiel"].condition) == (1, Condition.WAITING_FOR_USER)
    # Es zählt das Terminal, in dem zuletzt etwas geschah.
    second, spiel.pid = spiel.pid, first
    world.claude.now += timedelta(seconds=5)
    spiel.register("busy")
    assert world.look()["Spiel"].condition is Condition.WORKING
    assert world.claude.started(second)
    del world.claude.processes[first]
    assert len(world.look()) == 1
    assert world.events == ()


def test_what_cannot_be_read_or_saved_is_said(
    world: World, spiel: FakeSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(_people: object) -> None:
        raise PermissionError

    with monkeypatch.context() as patch:
        patch.setattr(world.file, "save", full)
        world.claude.session("s-2", "Grafik")
        people = world.look()
        assert set(people) == {"Spiel", "Grafik"}
        assert said(world.hint) == "Rollen und Tische lassen sich nicht speichern (PermissionError)"
        with pytest.raises(PermissionError):
            world.staff.give_role(people["Spiel"].id, "Leitung")
        assert world.look()["Spiel"].role == "Spiel"
    world.look()
    assert world.hint is None
    for entry in world.claude.registry.iterdir():
        entry.write_text("[]", encoding="utf-8")
    world.look()
    assert said(world.hint) == "Session-Liste hat Einträge, aber keiner ist verständlich"


def test_the_file_is_written_only_when_something_changed(
    world: World, spiel: FakeSession, tmp_path: Path
) -> None:
    file = tmp_path / "eigenes" / "personen.json"
    world.look()
    written = file.stat().st_mtime_ns
    spiel.starts("t-1", "Read", file_path="tor.gd")
    world.look()
    assert file.stat().st_mtime_ns == written


def test_an_office_is_its_folder() -> None:
    assert office_id("e:\\beispiel\\MEIN SPIEL\\") == office_id(PROJECT)
    assert office_id(PROJECT + " 2") != office_id(PROJECT)


def test_the_card_keeps_the_messages_of_both_sides(world: World, spiel: FakeSession) -> None:
    grafik = world.claude.session("s-2", "Grafik")
    world.look()
    grafik.user("Mal ein Tor")
    spiel.sends("t-1", "Grafik", "Das Tor ist fertig")
    people = world.look()
    [wish, sent] = sorted(
        (event for event in world.events if isinstance(event, Message)),
        key=lambda message: message.sender != USER,
    )
    assert people["Spiel"].messages == (sent,)
    assert set(people["Grafik"].messages) == {wish, sent}
    grafik.quits()
    assert set(world.look()["Grafik"].messages) == {wish, sent}
    spiel.clears("s-3")
    assert world.look()["Spiel"].messages == (sent,)
    world.open()  # Nach einem Neustart weiß das Büro nur, was es seitdem gesehen hat.
    assert world.look()["Spiel"].messages == ()


def test_a_session_started_by_the_office_can_be_steered(world: World, spiel: FakeSession) -> None:
    world.claude.session("s-2", "Von Hand gestartet")
    letter = Letter("1", "Nimm Grün", BEGIN)
    world.post.reports("k-1", session="s-1", letters=(letter,))
    people = world.look()
    assert (people["Spiel"].steerable, people["Spiel"].mailbox) == (True, "k-1")
    assert people["Spiel"].letters == (letter,)
    assert (people["Von Hand gestartet"].steerable, people["Von Hand gestartet"].mailbox) == (
        False, None,
    )  # fmt: skip
    spiel.clears("s-3")
    assert world.look()["Spiel"].mailbox == "k-1"
    spiel.quits()
    gone = world.look()["Spiel"]
    assert (gone.condition, gone.steerable, gone.mailbox, gone.letters) == (
        Condition.AWAY, False, None, (),
    )  # fmt: skip


def test_a_message_from_the_office_is_heard_when_it_arrives(
    world: World, spiel: FakeSession
) -> None:
    def said() -> list[tuple[str, str, int, datetime]]:
        return [
            (event.sender, event.text, event.enclosures, event.at)
            for event in world.events
            if isinstance(event, Message)
        ]

    old = Letter("1", "Von gestern", BEGIN, delivered=BEGIN)
    first, second = Letter("2", "Nimm Grün", BEGIN), Letter("3", "", BEGIN, enclosures=2)
    world.look()
    world.post.reports("k-1", session="s-1", letters=(old, first))
    world.look()  # Was schon zugestellt war, als wir den Briefkasten zuerst sahen, zählt nicht.
    world.post.reports("k-1", letters=(old, first, second))
    assert world.look()["Spiel"].messages == ()
    assert said() == []
    arrived = world.claude.now.astimezone(UTC)
    first, second = replace(first, delivered=arrived), replace(second, delivered=arrived)
    world.post.reports("k-1", letters=(old, first, second))
    person = world.look()["Spiel"]
    assert said() == [(USER, "Nimm Grün", 0, arrived), (USER, "", 2, arrived)]
    assert [message.text for message in person.messages] == ["Nimm Grün", ""]
    # Der Briefkasten rechnet in UTC, das Büro in der Zeit dieses Rechners.
    [_, shown, _] = person.letters
    assert shown.delivered
    zones = {
        shown.written.utcoffset(),
        shown.delivered.utcoffset(),
        person.messages[0].at.utcoffset(),
    }
    assert zones == {world.claude.now.utcoffset()}
    world.look()
    assert said() == []


def test_two_pictures_without_words_stay_two_messages(world: World, spiel: FakeSession) -> None:
    """Beide kommen im selben Augenblick an. Die Seite ordnet ihre Zeilen nach der Kennung zu."""
    letters = [Letter("1", "", BEGIN, enclosures=1), Letter("2", "", BEGIN, enclosures=1)]
    world.post.reports("k-1", session="s-1", letters=tuple(letters))
    world.look()
    arrived = [replace(each, delivered=world.claude.now) for each in letters]
    world.post.reports("k-1", letters=tuple(arrived))
    first, second = world.look()["Spiel"].messages
    assert (first.at, first.text) == (second.at, second.text)
    assert first.id != second.id


def test_hold_first_lets_the_running_step_finish(world: World, spiel: FakeSession) -> None:
    world.post.reports("k-1", session="s-1")
    spiel.starts("t-1", "Edit", file_path="tor.gd")
    assert world.look()["Spiel"].pause is None
    world.post.hold("k-1")
    person = world.look()["Spiel"]
    assert (person.condition, person.activity, said(person.sentence), person.pause) == (
        Condition.WORKING, Activity.WRITING, "Hält an … Ändert tor.gd", Pause.STOPPING,
    )  # fmt: skip
    halted = world.claude.now + timedelta(milliseconds=500)
    world.post.reports("k-1", halted=halted)
    person = world.look()["Spiel"]
    assert said(person.sentence) == "Angehalten, bis du weitermachst"
    assert (person.condition, person.activity, person.pause, person.since) == (
        Condition.ON_HOLD, Activity.NOTHING, Pause.STOPPED, halted,
    )  # fmt: skip
    world.post.reports("k-1", hold=None, halted=None)
    assert world.look()["Spiel"].condition is Condition.WORKING


def test_the_hooks_know_of_an_approval_before_the_list_does(
    world: World, spiel: FakeSession
) -> None:
    spiel.starts("t-1", "Edit", file_path="tor.gd")
    world.look()
    world.post.reports("k-1", session="s-1", asks=Asks.APPROVAL, asked=world.claude.now)
    person = world.look()["Spiel"]
    assert (person.condition, person.needs_approval, said(person.sentence)) == (
        Condition.WAITING_FOR_USER, True, "Braucht deine Freigabe: Ändert tor.gd",
    )  # fmt: skip
    # Im Terminal erlaubt: Das Werkzeug läuft, sein Hook kommt erst danach.
    spiel.register("busy")
    assert world.look()["Spiel"].condition is Condition.WORKING
    world.post.reports("k-1", asks=Asks.ANSWER, asked=world.claude.now)
    person = world.look()["Spiel"]
    assert (person.condition, person.needs_approval, said(person.sentence)) == (
        Condition.WAITING_FOR_USER, False, "Wartet im Terminal auf deine Antwort",
    )  # fmt: skip


def test_an_inquiry_stands_at_the_person_with_the_clock_on_the_wall(
    world: World, spiel: FakeSession
) -> None:
    spiel.starts("t-1", "AskUserQuestion")
    question = Question("Rot oder weiß?", options=(Option("Rot"), Option("Weiß")))
    asked = world.claude.now.astimezone(UTC)
    world.post.reports("k-1", session="s-1", inquiry=Inquiry("f-1", (question,), asked))
    person = world.look()["Spiel"]
    assert (person.condition, said(person.sentence), person.since) == (
        Condition.WAITING_FOR_USER, "Rot oder weiß?", asked,
    )  # fmt: skip
    assert person.inquiry
    assert (person.inquiry.id, person.inquiry.questions) == ("f-1", (question,))
    assert person.inquiry.at.utcoffset() == world.claude.now.utcoffset()
    spiel.quits()
    assert world.look()["Spiel"].inquiry is None


def test_waiting_for_the_user_goes_before_a_hold_that_has_not_stopped_yet(
    world: World, spiel: FakeSession
) -> None:
    world.post.reports("k-1", session="s-1", hold=BEGIN)
    spiel.register("waiting", waitingFor="permission prompt")
    person = world.look()["Spiel"]
    assert (person.condition, person.pause) == (Condition.WAITING_FOR_USER, Pause.STOPPING)


def test_unreadable_mailboxes_do_not_empty_the_office(world: World, spiel: FakeSession) -> None:
    world.post.reports("k-1", session=spiel.id)
    world.post.unreadable = True
    assert world.look()["Spiel"].steerable is False
    assert said(world.hint) == "Briefkästen nicht lesbar (PermissionError)"


def test_an_answer_counts_when_the_turn_is_over(world: World, spiel: FakeSession) -> None:
    spiel.says("Ich sehe nach.")
    assert world.look()["Spiel"].answered is None
    spiel.starts("t-1", "Read", file_path="tor.gd")
    spiel.ends("t-1")
    spiel.says("Fertig. Soll es rot werden?")
    said = world.claude.now
    spiel.finishes()
    spiel.register("idle")
    person = world.look()["Spiel"]
    # Eine Frage im Text macht sie nicht zu einer, die wartet.
    assert (person.answered, person.condition) == (said, Condition.FREE)
    assert world.look()["Spiel"].answered == said
    spiel.quits()
    assert world.look()["Spiel"].answered == said


def test_who_deleted_something_has_tidied(world: World, spiel: FakeSession) -> None:
    def run(call: str, command: str, *, failed: bool = False) -> datetime | None:
        spiel.starts(call, "Bash", command=command)
        assert world.look()["Spiel"].tidied == before
        ended.append(world.claude.now)
        spiel.ends(call, failed=failed)
        return world.look()["Spiel"].tidied

    before, ended = None, list[datetime]()
    assert run("t-1", "ls bilder") is None
    assert run("t-2", "rm bilder/alt.png", failed=True) is None
    before = run("t-3", "rm bilder/alt.png")
    assert before == ended[-1]
    assert run("t-4", "ls bilder") == before
    assert run("t-5", "git branch -d nebel") == ended[-1] != before


@pytest.mark.parametrize(("status", "helpers"), [("idle", 1), ("shell", 0), ("busy", 0)])
def test_an_answer_counts_although_something_still_runs_in_the_background(
    world: World, spiel: FakeSession, status: str, helpers: int
) -> None:
    spiel.says("Drei Helfer sind unterwegs. Soll ich danach das Tor bauen?")
    said = world.claude.now
    assert world.look()["Spiel"].answered is None
    spiel.finishes(helpers=helpers)
    spiel.register(status)
    person = world.look()["Spiel"]
    assert (person.answered, person.condition) == (said, Condition.WORKING)
    # Der Helfer meldet sich, und sie arbeitet weiter. Gelesen hat der Nutzer dadurch nichts.
    spiel.woken("Ein Helfer ist fertig.")
    spiel.register("busy")
    assert world.look()["Spiel"].answered == said


def test_an_answer_counts_when_only_the_list_knows_that_the_turn_is_over(
    world: World, spiel: FakeSession
) -> None:
    helper = spiel.helper("h-1")
    helper.starts("h", "Read", file_path="tor.gd")
    spiel.says("Der Helfer sucht noch.")
    said = world.claude.now
    assert world.look()["Spiel"].answered is None
    spiel.register("idle")
    person = world.look()["Spiel"]
    assert (person.answered, person.condition) == (said, Condition.WORKING)


def test_a_text_before_a_question_is_no_answer_yet(world: World, spiel: FakeSession) -> None:
    world.post.reports("b-1", session="s-1")
    spiel.register("idle")
    spiel.user("Mal den Leuchtturm")
    spiel.says("Eines muss ich noch wissen.")
    asked = Inquiry("f-1", (Question("Rot oder weiß?"),), world.claude.now)
    world.post.reports("b-1", inquiry=asked)
    # Die Liste hinkt hinterher und nennt sie noch frei.
    person = world.look()["Spiel"]
    assert (person.condition, person.answered) == (Condition.WAITING_FOR_USER, None)


def test_who_writes_has_read_the_answer(world: World, spiel: FakeSession) -> None:
    spiel.says("Fertig.")
    spiel.finishes()
    spiel.register("idle")
    said = world.claude.now
    assert world.look()["Spiel"].answered == said
    spiel.user("Danke, jetzt die Tür")
    assert world.look()["Spiel"].answered is None
    spiel.says("Mach ich.")
    spiel.interrupted()
    assert world.look()["Spiel"].answered is None


def test_a_letter_from_the_office_also_means_the_answer_was_read(
    world: World, spiel: FakeSession
) -> None:
    world.post.reports("b-1", session="s-1", free=True)
    spiel.says("Fertig.")
    spiel.finishes()
    spiel.register("idle")
    assert world.look()["Spiel"].answered
    letter = Letter("1", "Und die Tür?", world.claude.now)
    world.post.reports("b-1", letters=(letter,))
    assert world.look()["Spiel"].answered
    arrived = replace(letter, delivered=world.claude.now)
    world.post.reports("b-1", letters=(arrived,))
    assert world.look()["Spiel"].answered is None
    assert world.look()["Spiel"].answered is None  # Im Protokoll steht davon noch nichts.
    spiel.woken("[Büro 0123456789abcdef] Und die Tür?")
    spiel.says("Auch fertig.")
    spiel.finishes()
    assert world.look()["Spiel"].answered


def test_a_message_from_another_session_does_not_mean_the_answer_was_read(
    world: World, spiel: FakeSession
) -> None:
    grafik = world.claude.session("s-2", "Grafik")
    grafik.user("Mal ein Tor")
    spiel.says("Fertig.")
    spiel.finishes()
    spiel.register("idle")
    said = world.look()["Spiel"].answered
    assert said
    grafik.sends("m-1", "Spiel", "Das Bild ist da")
    spiel.hears(grafik, "Das Bild ist da")
    spiel.starts("t-1", "Read", file_path="tor.png")
    spiel.register()
    assert world.look()["Spiel"].answered == said


def test_a_hook_that_still_talks_after_escape_starts_nothing(
    world: World, spiel: FakeSession
) -> None:
    spiel.starts("t-1", "Bash", command="dir")
    spiel.interrupted()
    spiel.register(None)
    spiel.told("Räum hinter dir auf.")
    assert world.look()["Spiel"].condition is Condition.FREE


def crew(*roles: str) -> Team:
    return Team(jobs=tuple(Job(role, "arbeitet") for role in roles))


def arrange(world: World, *roles: str) -> None:
    """Die Team-Dateien sind gelesen, noch vor der nächsten Runde."""
    world.staff.arrange(crews_of(tuple(world.offices), {"spiel": crew(*roles)}))


def desks(world: World) -> dict[str, Desk | None]:
    return {name: person.desk for name, person in world.look().items()}


def test_the_roles_of_the_project_have_the_desks_before_anybody_comes(world: World) -> None:
    arrange(world, "Leitung", "Programmierung", "Ton")
    placed = {"Leitung": Desk.LEAD, "Programmierung": Desk.GAME, "Ton": Desk.ART}
    assert world.staff.places() == {"spiel": placed}
    # Nachgefragt ist nicht vergeben.
    assert world.staff.places_for("spiel", ["Leitung", "Ton", "Licht"]) == {
        "Leitung": Desk.LEAD,
        "Ton": Desk.ART,
        "Licht": Desk.INDUSTRY,
    }
    assert world.staff.places() == {"spiel": placed}
    assert world.places.load() == {"spiel": placed}


@pytest.mark.parametrize(
    ("language", "lead"), [(Language.GERMAN, "Leitung"), (Language.ENGLISH, "Lead")]
)
def test_without_a_team_the_desk_of_the_lead_has_the_name_of_the_office(
    world: World, language: Language, lead: str
) -> None:
    """In einem leeren Ordner ist noch niemand da und kein Team eingerichtet (TB-172)."""
    [office] = world.offices
    world.offices = [replace(office, language=language, roles=OfficeRoles(language=language))]
    world.look()
    readings = Readings(tuple(world.offices), world.people, places=world.staff.places())
    [shown] = assemble(world.claude.now, readings, ()).offices
    assert {row.offer.role: row.desk for row in shown.roles if row.desk} == {lead: Desk.LEAD}


def test_nobody_moves_when_a_role_comes_or_goes_or_the_office_restarts(world: World) -> None:
    world.teams = {"spiel": crew("Leitung", "Programmierung", "Ton")}
    for number, name in enumerate(("Leitung", "Programmierung", "Ton", "Weiter am Kran")):
        world.claude.session(f"s-{number}", name).user("Los")
    before = {
        "Leitung": Desk.LEAD,
        "Programmierung": Desk.GAME,
        "Ton": Desk.ART,
        "Weiter am Kran": Desk.FREE_1,
    }
    assert desks(world) == before
    world.teams = {"spiel": crew("Leitung", "Licht", "Programmierung", "Ton")}
    assert desks(world) == before
    assert world.staff.places()["spiel"]["Licht"] is Desk.INDUSTRY
    world.open()
    world.teams = {}  # Beim Start sind die Leute schon da, bevor die Team-Dateien gelesen sind.
    assert desks(world) == before
    world.teams = {"spiel": crew("Leitung", "Licht", "Ton")}
    assert desks(world) == before
    assert world.staff.places()["spiel"] == {
        "Leitung": Desk.LEAD,
        "Licht": Desk.INDUSTRY,
        "Ton": Desk.ART,
    }


@pytest.mark.parametrize("restarted", [False, True])
def test_a_new_role_gets_an_empty_desk_and_not_that_of_a_guest(
    world: World, restarted: bool
) -> None:
    six = ["Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester"]
    seven = [*six, "Ton"]
    world.teams = {"spiel": crew(*six)}
    world.claude.session("s-1", "Weiter am Kran").user("Los")
    assert desks(world) == {"Weiter am Kran": Desk.FREE_1}
    if restarted:
        world.open()
    else:
        assert world.staff.places_for("spiel", seven)["Ton"] is Desk.FREE_2
    # Die Team-Dateien sind schneller gelesen, als die nächste Runde kommt.
    arrange(world, *seven)
    assert world.staff.places()["spiel"]["Ton"] is Desk.FREE_2
    world.teams = {"spiel": crew(*seven)}
    world.claude.session("s-2", "Ton").user("Los")
    for _ in range(2):
        assert desks(world) == {"Weiter am Kran": Desk.FREE_1, "Ton": Desk.FREE_2}
        assert world.places.load()["spiel"]["Ton"] is Desk.FREE_2
        world.open()


@pytest.mark.parametrize("restarted", [False, True])
@pytest.mark.parametrize(
    ("team", "somebody"),
    [
        (["Leitung", "Programmierung", "Gestaltung", "Test", "Regatten"], "Grafik"),
        (["Leitung", *(f"Rolle {number}" for number in range(1, 12))], "Rolle 9"),
    ],
    ids=["eine Rolle von außerhalb", "eine Rolle ohne Platz"],
)
def test_while_the_team_is_unknown_nobody_loses_a_desk(
    world: World, team: list[str], somebody: str, restarted: bool
) -> None:
    world.teams = {"spiel": crew(*team)}
    world.claude.session("s-1", somebody).user("Los")
    seat = desks(world)
    placed, kept = world.staff.places()["spiel"], world.places.load()["spiel"]
    assert somebody not in placed
    # `ABLAUF.md` fehlt kurz, oder beim Start sind die Leute vor den Team-Dateien gelesen.
    if restarted:
        world.open()
    world.teams = {}
    world.look()
    world.look()
    world.teams = {"spiel": crew(*team)}
    after = desks(world)
    assert world.staff.places()["spiel"] == placed
    assert world.places.load()["spiel"] == kept
    if seat[somebody]:
        assert after == seat


def test_while_the_team_is_unknown_no_guest_takes_the_desk_of_a_missing_role(world: World) -> None:
    team = ["Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester"]
    world.teams = {"spiel": crew(*team)}
    for number in range(4):
        world.claude.session(f"s-{number}", f"Gast {number}").user("Los")
    before = desks(world)
    assert sorted(before.values(), key=str) == [None, Desk.FREE_1, Desk.FREE_2, Desk.FREE_3]
    world.open()
    world.teams = {}
    assert desks(world) == before
    world.teams = {"spiel": crew(*team)}
    world.claude.session("s-5", "Industrie").user("Los")
    assert desks(world) == {**before, "Industrie": Desk.INDUSTRY}


def test_without_a_team_nobody_loses_the_desk_to_whoever_comes_later(world: World) -> None:
    world.claude.session("s-1", "Weiter am Kran").user("Los")
    [person] = world.look().values()
    world.staff.give_role(person.id, "Ton")
    assert desks(world) == {"Weiter am Kran": Desk.GAME}
    world.claude.session("s-2", "Spiel").user("Los")
    for _ in range(2):
        seats = desks(world)
        assert seats["Weiter am Kran"] is Desk.GAME
        assert world.staff.places()["spiel"] == {
            "Leitung": Desk.LEAD,
            "Ton": Desk.GAME,
            "Spiel": seats["Spiel"],
        }
        world.open()
    assert world.places.load() == {}


def test_after_a_restart_only_the_last_day_counts_for_who_has_a_desk(world: World) -> None:
    team = ["Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester"]
    world.teams = {"spiel": crew(*team)}
    long_gone = [world.claude.session(f"s-{number}", f"Gast {number}") for number in (1, 2)]
    for guest in long_gone:
        guest.user("Los")
    assert desks(world) == {"Gast 1": Desk.FREE_1, "Gast 2": Desk.FREE_2}
    for guest in long_gone:
        guest.quits()
    world.look()
    world.claude.now += timedelta(days=1)
    world.look()
    world.claude.session("s-3", "Gast 3").user("Los")
    assert desks(world) == {"Gast 3": Desk.FREE_1}
    world.open()
    arrange(world, *team, "Ton")
    # „Gast 2“ saß gestern an diesem Tisch und hält ihn nicht mehr frei.
    assert world.staff.places()["spiel"]["Ton"] is Desk.FREE_2
    assert world.places.load()["spiel"]["Ton"] is Desk.FREE_2


def test_where_somebody_rendered_the_office_remembers_it(world: World, spiel: FakeSession) -> None:
    world.look()
    assert world.staff.rendered() == frozenset()
    spiel.starts("t-1", "Bash", command="blender -b kran.blend -a")
    assert world.look()["Spiel"].activity is Activity.RENDERING
    assert world.staff.rendered() == {"spiel"}
    spiel.quits()
    world.look()
    assert world.staff.rendered() == {"spiel"}


def test_two_offices_seat_their_own_teams(world: World) -> None:
    world.offices = (GAME, SITE)
    world.teams = {"spiel": crew("Leitung", "Spiel", "Tester"), "seite": crew("Texte", "Leitung")}
    world.claude.session("s-1", "Tester").user("Los")
    world.claude.session("s-2", "Texte", SITE.folder).user("Los")
    assert desks(world) == {"Tester": Desk.TESTER, "Texte": Desk.GAME}
    assert world.staff.places() == {
        "spiel": {"Leitung": Desk.LEAD, "Spiel": Desk.GAME, "Tester": Desk.TESTER},
        "seite": {"Texte": Desk.GAME, "Leitung": Desk.LEAD},
    }
    world.offices = (GAME,)
    world.look()
    assert set(world.staff.places()) == {"spiel"}
    assert set(world.places.load()) == {"spiel", "seite"}  # Es kann wieder aufgehen.


def test_with_more_roles_than_desks_the_last_ones_sit_at_the_meeting_table(world: World) -> None:
    roles = ["Leitung", *(f"Rolle {number}" for number in range(1, 12))]
    world.teams = {"spiel": crew(*roles)}
    for number, role in enumerate(roles):
        world.claude.session(f"s-{number}", role).user("Los")
    seats = desks(world)
    assert [role for role in roles if seats[role] is None] == roles[9:]
    assert {seats[role] for role in roles[:9]} == set(Desk)


def test_without_a_team_only_the_lead_and_whoever_is_there_have_a_desk(
    world: World, spiel: FakeSession
) -> None:
    assert world.staff.places() == {"spiel": {"Leitung": Desk.LEAD, "Spiel": Desk.GAME}}
    spiel.quits()
    world.look()
    assert "Spiel" in world.staff.places()["spiel"]  # Bis Mitternacht.
    world.claude.now += timedelta(days=1)
    world.look()
    assert world.staff.places() == {"spiel": {"Leitung": Desk.LEAD}}


def test_a_ready_made_role_sits_at_a_free_desk_unless_the_team_has_it(world: World) -> None:
    """„Ideen“ startet jedes Büro, und niemand aus dem Team soll dafür den Platz hergeben."""
    world.claude.session("s-1", "Ideen (Mein Spiel)").user("Los")
    for team in ({}, {"spiel": crew("Leitung", "Ton")}):
        world.teams = team
        [person] = world.look().values()
        assert (person.role, person.desk) == ("Ideen", Desk.FREE_1)
        assert "Ideen" not in world.staff.places()["spiel"]
    world.teams = {"spiel": crew("Leitung", "Ton", "Ideen")}
    assert desks(world) == {"Ideen (Mein Spiel)": Desk.FREE_1}
    assert world.staff.places()["spiel"]["Ideen"] is Desk.FREE_1
    world.teams = {}
    world.look()
    assert world.staff.places()["spiel"]["Ideen"] is Desk.FREE_1


def test_a_team_is_called_by_its_words_only_where_it_has_the_role(world: World) -> None:
    world.offices = (GAME, SITE)
    world.teams = {"spiel": crew("Leitung", "Spiel"), "seite": crew("Leitung", "Test")}
    world.claude.session("s-1", "a1").user("Du bist Test.")
    world.claude.session("s-2", "b2", SITE.folder).user("Du bist Test.")
    assert {name: person.role for name, person in world.look().items()} == {
        "a1": None,
        "b2": "Test",
    }


def test_places_that_cannot_be_kept_are_named_and_tried_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_: object) -> None:
        raise PermissionError

    with monkeypatch.context() as broken:
        broken.setattr(world.places, "save", refuse)
        world.look()
        arrange(world, "Ton")  # Davon darf die Quelle „Team“ nicht ausfallen.
        world.look()
        assert said(world.hint) == "Rollen und Tische lassen sich nicht speichern (PermissionError)"
    world.teams = {"spiel": crew("Ton")}
    world.look()
    assert (world.hint, world.places.load()) == (
        None,
        {"spiel": {"Ton": Desk.GAME}},
    )


@pytest.mark.parametrize("files_first", [False, True])
def test_a_renamed_role_keeps_its_desk(world: World, spiel: FakeSession, files_first: bool) -> None:
    """Wer sie hat, bleibt sitzen, und wer danach mit ihr kommt, sitzt auch dort."""
    world.teams = {"spiel": crew("Leitung", "Spiel", "Ton")}
    assert desks(world) == {"Spiel": Desk.GAME}
    changed = (Change("Spiel", "Bau", ""), Change("Ton", "Musik", ""))
    world.offices = (replace(GAME, roles=OfficeRoles(changed=changed)),)
    renamed = ("Leitung", "Musik", "Bau")  # Die Leitung hat es eingetragen und umsortiert.
    if files_first:
        world.open()
        arrange(world, *renamed)
    world.teams = {"spiel": crew(*renamed)}
    placed = {"Leitung": Desk.LEAD, "Bau": Desk.GAME, "Musik": Desk.ART}
    for _ in range(2):
        [person] = world.look().values()
        assert (person.role, person.desk) == ("Bau", Desk.GAME)
        assert (world.staff.places(), world.places.load()) == ({"spiel": placed}, {"spiel": placed})
        world.open()
    spiel.quits()
    world.claude.session("s-2", "Bau (Mein Spiel)").user("Los")
    assert desks(world)["Bau (Mein Spiel)"] is Desk.GAME


SIX = ("Leitung", "Bau", "Grafik", "Industrie", "Performance", "Tester")


def rename_the_game(world: World) -> dict[str, dict[str, Desk]]:
    """„Spiel“ heißt jetzt „Bau“, die Sitzung noch wie früher. Liefert die gemerkten Plätze."""
    world.teams = {"spiel": crew("Leitung", "Spiel", *SIX[2:])}
    world.look()
    roles = OfficeRoles(changed=(Change("Spiel", "Bau", ""),))
    world.offices = (replace(GAME, roles=roles),)
    world.teams = {"spiel": crew(*SIX)}
    world.look()
    placed = {office: dict(places) for office, places in world.places.load().items()}
    assert placed["spiel"]["Bau"] is Desk.GAME
    return placed


@pytest.mark.parametrize("restarted", [False, True])
@pytest.mark.parametrize("gap", [(), ("Leitung", "Grafik")], ids=["ohne Team", "ohne ihre Zeile"])
def test_a_renamed_role_keeps_its_desk_while_the_team_does_not_name_it(
    world: World, spiel: FakeSession, gap: tuple[str, ...], restarted: bool
) -> None:
    """`ABLAUF.md` fehlt kurz, oder beim Start sind die Leute vor den Team-Dateien gelesen. Ihre
    Sitzung heißt noch „Spiel“, und so heißt auch eine eingebaute Rolle."""
    placed = rename_the_game(world)
    if restarted:
        world.open()
    for roles in (gap, gap, SIX, SIX):
        world.teams = {"spiel": crew(*roles)} if roles else {}
        [person] = world.look().values()
        assert (person.role, person.desk) == ("Bau", Desk.GAME)
        assert world.places.load() == placed
    spiel.clears("s-9")
    world.teams = {"spiel": crew(*gap)} if gap else {}
    [person] = world.look().values()
    assert (person.role, person.desk) == ("Bau", Desk.GAME)


def test_whoever_gave_away_a_renamed_role_leaves_its_desk_even_while_the_team_is_unknown(
    world: World, spiel: FakeSession
) -> None:
    placed = rename_the_game(world)
    [person] = world.look().values()
    relieved = Relief(world.claude.now, "1", "Bau", relieved=world.claude.now)
    world.staff.note_relief(person.id, relieved)
    for teams in ({}, {"spiel": crew(*SIX)}):
        world.teams = teams
        [person] = world.look().values()
        assert (person.role, person.desk) == (None, Desk.FREE_1)
        assert world.places.load() == placed


def test_a_role_that_becomes_the_lead_moves_to_the_desk_of_the_lead(
    world: World, spiel: FakeSession
) -> None:
    own, changed = (Job("Spiel", ""), Job("Ton", "")), (Change("Spiel", "Leitung", ""),)
    world.offices = (replace(GAME, roles=OfficeRoles(own=own)),)
    assert desks(world) == {"Spiel": Desk.GAME}
    own = (Job("Leitung", ""), Job("Ton", ""))
    world.offices = (replace(GAME, roles=OfficeRoles(own=own, changed=changed)),)
    assert desks(world) == {"Spiel": Desk.LEAD}


def test_a_hidden_role_leaves_the_room_and_comes_back_to_its_desk(world: World) -> None:
    world.teams = {"spiel": crew("Leitung", "Programmierung", "Ton")}
    world.look()
    all_three = {"Leitung": Desk.LEAD, "Programmierung": Desk.GAME, "Ton": Desk.ART}
    assert world.staff.places() == {"spiel": all_three}
    world.offices = (replace(GAME, roles=OfficeRoles(hidden=("Programmierung",))),)
    world.look()
    assert world.staff.places() == {"spiel": {"Leitung": Desk.LEAD, "Ton": Desk.ART}}
    # Wer sie trotzdem hat, sitzt an ihrem Tisch.
    session = world.claude.session("s-1", "Programmierung")
    session.user("Los")
    assert desks(world) == {"Programmierung": Desk.GAME}
    assert world.staff.places() == {"spiel": all_three}


def test_a_hidden_role_has_no_desk_even_if_somebody_had_it_today(world: World) -> None:
    world.teams = {"spiel": crew("Leitung", "Programmierung", "Ton")}
    session = world.claude.session("s-1", "Programmierung")
    session.user("Los")
    assert desks(world) == {"Programmierung": Desk.GAME}
    session.quits()
    world.look()
    world.offices = (replace(GAME, roles=OfficeRoles(hidden=("Programmierung",))),)
    without = {"spiel": {"Leitung": Desk.LEAD, "Ton": Desk.ART}}
    # Die Team-Dateien sind oft vor der nächsten Runde gelesen: Beide Wege sagen dasselbe.
    world.staff.arrange(crews_of(world.offices, world.teams))
    assert world.staff.places() == without
    world.look()
    assert world.staff.places() == without
    # Zurückgeholt steht ihr Tisch, wo er stand.
    world.offices = (GAME,)
    world.look()
    assert world.staff.places() == {"spiel": {**without["spiel"], "Programmierung": Desk.GAME}}


class TestTerminals:
    """Wer im Hintergrund startet und sich nicht meldet, sitzt trotzdem da."""

    @staticmethod
    def starts(world: World, mailbox: str = "k-1", session: str = "s-9") -> str:
        name = "Spiel (Mein Spiel)"
        background = Background(session, world.claude.now, name, "Ende")
        world.orders.write(mailbox, "", [], "", None, background)
        world.computer.consoles[70] = False
        world.orders.reports(mailbox, window=70, held=True)
        return world.staff.expect(session, "spiel", name, "Spiel", WORKTREE)

    @staticmethod
    def later(world: World, seconds: int = 15) -> dict[str, Person]:
        world.claude.now += timedelta(seconds=seconds)
        return world.look()

    def test_a_session_in_the_background_has_a_terminal(self, world: World) -> None:
        self.starts(world)
        world.claude.session("s-9", "Spiel (Mein Spiel)").user("Guten Tag")
        [person] = world.look().values()
        assert person.terminal
        assert (person.terminal.id, person.terminal.visible) == ("k-1", False)
        assert world.computer.consoles == {70: False}
        # Ist ihr Büro zu, sähe sie niemand. Also kommt ihr Fenster.
        world.offices = ()
        assert world.look() == {}
        assert world.computer.consoles == {70: True}

    def test_whoever_never_answers_raises_a_hand(self, world: World) -> None:
        expected = self.starts(world)
        assert world.look() == {}
        [person] = self.later(world).values()
        assert (person.id, person.desk, person.steerable) == (expected, Desk.GAME, False)
        assert (person.name, person.role) == ("Spiel (Mein Spiel)", "Spiel")
        assert person.condition is Condition.WAITING_FOR_USER
        assert person.folder == WORKTREE  # Sonst begänne dort noch jemand.
        assert said(person.sentence).startswith("Meldet sich nicht.")
        readings = Readings((GAME,), (person,), checkouts={GAME.id: None})
        state = assemble(world.claude.now, readings, ())
        [obstacle] = state.closing.obstacles
        assert german(obstacle.reason) == "Spiel (Mein Spiel) braucht dich im Terminal."
        # Der Nutzer hat geantwortet, und sie kommt.
        world.claude.session("s-9", "Spiel (Mein Spiel)").user("Guten Tag")
        [person] = world.look().values()
        assert (person.id, person.terminal and person.terminal.trouble) == (expected, None)

    def test_whoever_raises_a_hand_sits_at_the_desk_of_the_role(self, world: World) -> None:
        """Auch in einem Team, in dem ihr Platz woanders ist, und wenn gerade einer dazukommt."""
        world.teams = {"spiel": crew("Leitung", "Ton", "Spiel")}
        world.look()
        placed = {"Leitung": Desk.LEAD, "Spiel": Desk.GAME, "Ton": Desk.ART}
        assert world.staff.places() == {"spiel": placed}
        self.starts(world)
        assert [person.desk for person in self.later(world).values()] == [Desk.GAME]
        world.claude.session("s-1", "Weiter am Kran").user("Los")
        world.teams = {"spiel": crew("Leitung", "Spiel")}
        assert desks(world) == {"Spiel (Mein Spiel)": Desk.GAME, "Weiter am Kran": Desk.FREE_1}

    def test_whoever_was_never_a_session_leaves_nobody_behind(self, world: World) -> None:
        self.starts(world)
        assert self.later(world)
        world.orders.reports("k-1", held=False)
        assert world.look() == {}

    def test_an_error_after_work_calls_and_then_somebody_left(self, world: World) -> None:
        expected = self.starts(world)
        session = world.claude.session("s-9", "")
        session.user("Guten Tag")
        session.write(b'{"type":"ai-title","aiTitle":"Das Tor"}\n')
        world.look()
        session.quits()
        world.orders.reports("k-1", failed=True)
        [person] = world.look().values()
        assert (person.id, person.title) == (expected, "Das Tor")
        assert said(person.sentence).startswith("Claude Code hat sich mit einem Fehler beendet.")
        world.orders.reports("k-1", held=False)
        [person] = world.look().values()
        assert (person.condition, person.terminal) == (Condition.AWAY, None)

    def test_in_a_closed_office_the_window_comes_at_once(self, world: World) -> None:
        self.starts(world)
        world.offices = (SITE,)
        assert self.later(world) == {}
        assert world.computer.consoles == {70: True}
