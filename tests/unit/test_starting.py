"""Sitzungen starten, fortsetzen und zeigen: jede Zusage und jede Absage, über echtes HTTP."""

import json
from collections.abc import Callable, Collection, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx2
import pytest

from officorama.board.adapters.access_files import AccessFiles
from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Column
from officorama.board.domain.refusals import BoardError
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.own_files import PeopleFile, PlacesFile
from officorama.buero.adapters.session_starts import SessionStarts
from officorama.buero.application.building import Building
from officorama.buero.application.staff import Staff
from officorama.buero.application.starting import ON_THE_WAY, Starting
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offers import duty
from officorama.buero.domain.readings import Condition, Office, Person, Relief
from officorama.buero.domain.roles import GUESTS
from officorama.buero.domain.slimming import OfficeSlim
from officorama.buero.domain.squads import SquadMember
from officorama.buero.domain.starting import (
    CHOICE,
    Earlier,
    RoleStartingError,
    RoleTakenError,
    UnknownRoleError,
    UnknownSessionError,
)
from officorama.buero.ports.starts import Starts
from officorama.shared.language import sentence
from officorama.sitzungen.application.running import Running
from officorama.sitzungen.domain.earlier import EarlierSession
from officorama.steuerung.application.launching import Launcher
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.launch import (
    NetworkFolderError,
    NoClaudeError,
    NoWindowError,
    StillRunningError,
    UnclearSessionsError,
    WindowOpenError,
)
from officorama.steuerung.domain.models import PRESET, ModelChoice
from officorama.steuerung.domain.post import LONGEST_TEXT
from officorama.steuerung.domain.slim import TOOLS, Extra, Kind, Stock
from officorama.team.domain.procedure import read_procedure
from officorama.team.domain.team import Job, Team
from tests.unit.boards import GAME, Desk
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.terminals import FakeOrders, FakeTerminals
from tests.unit.test_app import HEADERS, running

FOLDER = "D:\\Hafen & Söhne; neu"
WORKTREE = FOLDER + "\\.claude\\worktrees\\kran"
NAME = "Hafen Söhne neu"


GIMP, BLENDER = (Extra(Kind.PLUGIN, name) for name in ("gimp@laden", "blender@laden"))


class FakeShelf:
    def __init__(self, *extras: Extra) -> None:
        self.stock = Stock(frozenset(extras))

    def look(self, folder: str) -> Stock:
        assert folder == FOLDER
        return self.stock


def talk(identifier: str, role: str | None = "Spiel", folder: str = FOLDER) -> Earlier:
    return Earlier(identifier, folder, NOON, f"Gespräch {identifier}", role)


class FakeStarts(Starts):
    def __init__(self) -> None:
        self.live: set[str] = set()
        self.unclear = False
        self.open: set[str] = set()
        """In deren Fenster läuft inzwischen etwas anderes."""
        self.talks: tuple[Earlier, ...] = ()
        self.team: Collection[str] = ()
        self.started: list[tuple[str, str | None, str | None]] = []
        self.places: list[tuple[str, str | None]] = []
        """Je Start das Büro und die Rolle."""
        self.models: list[ModelChoice] = []
        self.tasks: list[str | None] = []
        self.assignments: list[str] = []
        self.earlier_starts: dict[str, datetime] = {}
        """Je Rolle, wen das Büro vor seinem Neustart startete."""
        self.windows: dict[str, str] = {}
        """Je Person, die sich in ihrem offenen Fenster nie meldete, der Ordner."""
        self.relieved: list[Sequence[Actor]] = []
        self.kept: list[Collection[Extra] | None] = []
        self.shown: list[str] = []
        self.shared = False
        self.fails: Exception | None = None

    def running(self) -> Collection[str]:
        if self.unclear:
            raise UnclearSessionsError
        return self.live

    def earlier(self, folder: str, team: Collection[str] = ()) -> Iterable[Earlier]:
        assert folder == FOLDER
        self.team = team
        return iter(self.talks)

    def start(
        self,
        office: str,
        folder: str,
        model: ModelChoice,
        name: str | None = None,
        resume: str | None = None,
        role: str | None = None,
        task: str | None = None,
        assignment: str = "",
        relieves: Sequence[Actor] = (),
        kept: Collection[Extra] | None = None,
        foresee: Callable[[str], None] = lambda _: None,
    ) -> None:
        if self.fails:
            raise self.fails
        if resume in self.live:
            raise StillRunningError
        if resume in self.open:
            raise WindowOpenError
        if resume and self.unclear:
            raise UnclearSessionsError
        foresee(resume or "neu")
        self.started.append((folder, name, resume))
        self.places.append((office, role))
        self.models.append(model)
        self.tasks.append(task)
        self.assignments.append(assignment)
        self.relieved.append(relieves)
        self.kept.append(kept)

    def expected(self, office: str, role: str) -> datetime | None:
        return self.earlier_starts.get(role)

    def waiting(self, before: datetime) -> Mapping[str, str]:
        return self.windows

    def board_command(self, office: str, person: str, session: str, role: str | None) -> str:
        if self.fails:
            raise self.fails
        return f"claude --resume {session} {office}/{person} {role}"

    def show(self, session: str) -> bool:
        if self.fails:
            raise self.fails
        self.shown.append(session)
        return self.shared


class Scene:
    def __init__(self) -> None:
        self.now: datetime = NOON
        self.office = Office("hafen", "Mein Hafen", FOLDER)
        self.people: tuple[Person, ...] = ()
        self.team: Team | None = None
        self.starts = FakeStarts()
        self.starting = Starting(
            self.starts,
            lambda: (self.office,),
            lambda: self.people,
            lambda: {"hafen": self.team} if self.team else {},
            lambda: self.now,
        )


@pytest.fixture
def scene() -> Scene:
    return Scene()


def test_a_new_session_is_named_after_its_role_and_folder(scene: Scene) -> None:
    scene.starting.start("hafen", "Spiel")
    # Den Namen des Büros hat der Nutzer geschrieben. Er kommt in keinen Befehl.
    assert scene.starts.started == [(FOLDER, f"Spiel ({NAME})", None)]
    assert scene.starts.places == [("hafen", "Spiel")]


SONNET, HAIKU = ModelChoice("sonnet", "medium"), ModelChoice("haiku", "low")


def test_each_role_starts_with_what_was_chosen_for_it(scene: Scene) -> None:
    scene.starting.start("hafen", "Spiel")
    assert scene.starts.models == [ModelChoice("opus", "xhigh")]  # Voreinstellung
    scene.office = replace(scene.office, models=OfficeModels(HAIKU, {"Spiel": SONNET}))
    scene.starting.start("hafen", "Spiel", anyway=True)
    scene.starting.start("hafen", "Grafik")  # hat keine eigene Wahl
    assert scene.starts.models[1:] == [SONNET, HAIKU]


def test_a_model_for_this_start_only_changes_nothing_else(scene: Scene) -> None:
    scene.starts.talks = (talk("s-1"),)
    scene.starting.start("hafen", "Spiel", "s-1", SONNET)
    scene.starting.start("hafen", "Spiel", anyway=True)
    assert scene.starts.models == [SONNET, PRESET]


@pytest.mark.parametrize(
    ("role", "model"), [("Spiel", SONNET), ("Ton und Musik", HAIKU), (None, PRESET)]
)
def test_whoever_comes_back_gets_the_model_of_the_role(
    scene: Scene, role: str | None, model: ModelChoice
) -> None:
    models = OfficeModels(roles={"Spiel": SONNET, "Ton und Musik": HAIKU})
    scene.office = replace(scene.office, models=models)
    scene.people = (person("s-1", role=role, condition=Condition.AWAY),)
    scene.starts.talks = (talk("s-1"),)
    scene.starting.resume("s-1")
    assert scene.starts.models == [model]


def test_only_in_a_slim_office_something_is_left_out(scene: Scene) -> None:
    scene.starts.talks = (talk("s-1"),)
    scene.people = (person("s-1", role="Grafik", condition=Condition.AWAY),)
    chosen = OfficeSlim(False, frozenset({GIMP}), {"Grafik": frozenset({BLENDER})})
    for on in (False, True):
        scene.office = replace(scene.office, slim=replace(chosen, on=on))
        scene.starting.start("hafen", "Spiel", anyway=True)
        scene.starting.start("hafen", "Grafik", anyway=True)
        scene.now += ON_THE_WAY
        scene.starting.resume("s-1")
        scene.now += ON_THE_WAY
    assert scene.starts.kept == [None, None, None, {GIMP}, {GIMP, BLENDER}, {GIMP, BLENDER}]


def test_the_five_newest_of_the_role_stand_to_choose(scene: Scene) -> None:
    others = (talk("x", "Grafik"), talk("y", None), talk("lebt"))
    scene.starts.live = {"lebt"}
    scene.starts.talks = (*others, *(talk(f"s-{number}") for number in range(7)))
    chosen = scene.starting.earlier("hafen", "Spiel")
    assert [each.id for each in chosen] == [f"s-{number}" for number in range(CHOICE)]


def test_an_earlier_session_goes_on_where_it_last_was(scene: Scene) -> None:
    scene.starts.talks = (talk("s-1"), talk("s-2", folder=WORKTREE))
    scene.starting.start("hafen", "Spiel", "s-2")
    assert scene.starts.started == [(WORKTREE, f"Spiel ({NAME})", "s-2")]


def test_a_taken_role_asks_first(scene: Scene) -> None:
    scene.people = (person("p1", role="Spiel"),)
    with pytest.raises(RoleTakenError):
        scene.starting.start("hafen", "Spiel")
    assert scene.starts.started == []
    scene.starting.start("hafen", "Spiel", anyway=True)
    scene.starting.start("hafen", "Grafik")
    assert len(scene.starts.started) == 2


def test_nobody_asks_about_a_start_that_failed(scene: Scene) -> None:
    """Sie sitzt noch da, bis der Nutzer ihr Fenster schließt, aber es läuft nichts."""
    scene.starting.start("hafen", "Spiel")
    lost = Terminal("k-1", visible=True, since=scene.now, trouble=Trouble.FAILED)
    scene.people = (replace(person("p1", role="Spiel"), terminal=lost),)
    scene.starting.start("hafen", "Spiel")
    assert len(scene.starts.started) == 2
    scene.people = (replace(scene.people[0], terminal=replace(lost, trouble=Trouble.SILENT)),)
    with pytest.raises(RoleTakenError):
        scene.starting.start("hafen", "Spiel")


def test_whoever_left_or_sits_elsewhere_takes_no_role(scene: Scene) -> None:
    scene.people = (
        person("p1", role="Spiel", condition=Condition.AWAY),
        person("p2", office="turm", role="Spiel"),
    )
    scene.starting.start("hafen", "Spiel")
    assert len(scene.starts.started) == 1


def test_a_second_click_asks_while_the_first_is_on_the_way(scene: Scene) -> None:
    scene.starting.start("hafen", "Spiel")
    scene.now += ON_THE_WAY - timedelta(seconds=1)
    with pytest.raises(RoleStartingError):
        scene.starting.start("hafen", "Spiel")
    scene.now += timedelta(seconds=1)
    scene.starting.start("hafen", "Spiel")
    assert len(scene.starts.started) == 2


def test_after_a_failed_start_nobody_is_on_the_way(scene: Scene) -> None:
    scene.starts.fails = NoClaudeError()
    with pytest.raises(NoClaudeError):
        scene.starting.start("hafen", "Spiel")
    scene.starts.fails = None
    scene.starting.start("hafen", "Spiel")
    assert len(scene.starts.started) == 1


@pytest.mark.parametrize(
    ("role", "name"),
    [("Spiel", f"Spiel ({NAME})"), ("Regatten", None), ('Ton" & del', None), (None, None)],
)
def test_somebody_who_left_comes_back_with_the_latest_talk(
    scene: Scene, role: str | None, name: str | None
) -> None:
    """Eine Rolle, mit der das Büro niemanden startet, kommt in keinen Befehl."""
    gone = person("p1", role=role, condition=Condition.AWAY, sessions=("s-1", "s-2"))
    scene.people = (gone,)
    scene.starts.talks = (talk("s-2", folder=WORKTREE), talk("s-1"))
    scene.starting.resume("p1")
    assert scene.starts.started == [(WORKTREE, name, "s-2")]


def test_an_earlier_talk_comes_back_only_once_its_person_has_left(scene: Scene) -> None:
    here = person("p1", role="Spiel", sessions=("s-1", "s-2"))
    scene.people = (here,)
    scene.starts.talks = (talk("s-2"), talk("s-1"))
    with pytest.raises(StillRunningError):  # Sonst arbeiteten zwei an derselben Karte.
        scene.starting.resume("p1", "s-1", anyway=True)
    scene.people = (replace(here, condition=Condition.AWAY),)
    with pytest.raises(UnknownSessionError):
        scene.starting.resume("p1", "s-9")
    scene.starting.resume("p1", "s-1")
    assert scene.starts.started == [(FOLDER, f"Spiel ({NAME})", "s-1")]


def test_whoever_was_relieved_comes_back_with_the_old_role_only_after_a_question(
    scene: Scene,
) -> None:
    relief = Relief(NOON, "1", "Spiel", relieved=NOON)
    gone = person("p1", condition=Condition.AWAY, sessions=("s-1",), relief=relief)
    scene.people = (gone, person("p2", role="Spiel"))
    scene.starts.talks = (talk("s-1"),)
    with pytest.raises(RoleTakenError):
        scene.starting.resume("p1")
    scene.starting.resume("p1", anyway=True)
    assert scene.starts.started == [(FOLDER, f"Spiel ({NAME})", "s-1")]


def team(*roles: str) -> Team:
    return Team(jobs=tuple(Job(role, "") for role in roles))


@pytest.mark.parametrize("role", ["Industrie", "Performance"])
def test_a_role_that_is_no_longer_offered_goes_on(scene: Scene, role: str) -> None:
    """Das Büro einer Website bietet sie nicht mehr an. Wer sie hatte, macht trotzdem weiter: am
    nächsten Tag, im alten Gespräch und in einer frischen Sitzung."""
    website = ("Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer")
    scene.office = replace(scene.office, proposed=website)
    before = person("p1", role=role, sessions=("s-1",))
    scene.starts.talks = (talk("s-1", role),)
    name = f"{role} ({NAME})"
    assert not scene.starting.muster("hafen", SquadMember(role))
    scene.starting.relieve(before, role, None, SONNET, nullcontext(), anyway=True)
    scene.people = (replace(before, condition=Condition.AWAY),)
    assert [each.id for each in scene.starting.earlier("hafen", role)] == ["s-1"]
    scene.starting.resume("p1", anyway=True)
    assert scene.starts.started == [
        (FOLDER, name, None),
        (FOLDER, name, None),
        (FOLDER, name, "s-1"),
    ]


def test_a_team_starts_with_its_own_roles(scene: Scene) -> None:
    scene.team = team("Leitung", "Programmierung", "Ton und Musik")
    scene.starting.start("hafen", "Programmierung")
    scene.starting.start("hafen", "Ton und Musik")
    names = [f"Programmierung ({NAME})", f"Ton und Musik ({NAME})"]
    assert [name for _, name, _ in scene.starts.started] == names
    with pytest.raises(UnknownRoleError):  # Die gibt es in diesem Team nicht.
        scene.starting.start("hafen", "Spiel")
    scene.starts.talks = (talk("s-1", "Ton und Musik"), talk("s-2", "Leitung"))
    assert [each.id for each in scene.starting.earlier("hafen", "Ton und Musik")] == ["s-1"]
    assert list(scene.starts.team) == ["Leitung", "Programmierung", "Ton und Musik"]


@pytest.mark.parametrize("role", ["Ton und Musik", "Spiel"])
def test_somebody_of_a_team_comes_back_under_the_same_name(scene: Scene, role: str) -> None:
    scene.team = team("Leitung", "Ton und Musik")
    scene.people = (person("p1", role=role, condition=Condition.AWAY, sessions=("s-1",)),)
    scene.starts.talks = (talk("s-1"),)
    scene.starting.resume("p1")
    assert scene.starts.started == [(FOLDER, f"{role} ({NAME})", "s-1")]


def test_a_shared_window_names_the_tab(scene: Scene) -> None:
    scene.people = (person("p1", name="Kräne steuern", sessions=("s-1", "s-2")),)
    assert scene.starting.show("p1") is None
    scene.starts.shared = True
    assert scene.starting.show("p1") == "Kräne steuern"
    assert scene.starts.shown == ["s-2", "s-2"]


def test_a_guest_starts_beside_every_team_and_comes_back(scene: Scene) -> None:
    """Die Rollen der fertigen Vorlagen nennt kein Team, und keinem nehmen sie den Platz."""
    scene.team = team("Leitung", "Programmierung")
    for role in GUESTS:
        scene.starting.start("hafen", role)
    assert [name for _, name, _ in scene.starts.started] == [f"{role} ({NAME})" for role in GUESTS]
    scene.starts.talks = (talk("s-1", "Ideen"), talk("s-2", "Leitung"))
    assert [each.id for each in scene.starting.earlier("hafen", "Ideen")] == ["s-1"]
    scene.people = (person("p1", role="Ideen", condition=Condition.AWAY, sessions=("s-1",)),)
    scene.starting.resume("p1", anyway=True)
    assert scene.starts.started[-1] == (FOLDER, f"Ideen ({NAME})", "s-1")


def test_the_first_task_goes_along_once_however_often_the_user_clicks(scene: Scene) -> None:
    task = 'Bau "den" Kran:\n\n- 5 € & mehr\n- %PATH% 🚀'
    scene.people = (person("p1", role="Spiel"),)
    with pytest.raises(RoleTakenError):
        scene.starting.start("hafen", "Spiel", assignment=task)
    assert scene.starts.assignments == []
    scene.starting.start("hafen", "Spiel", assignment=f"\n{task}  ", anyway=True)
    scene.starts.talks = (talk("s-1", "Grafik"),)
    scene.starting.start("hafen", "Grafik", "s-1", assignment=task)
    with pytest.raises(RoleStartingError):
        scene.starting.start("hafen", "Grafik", assignment=task)
    scene.starting.start("hafen", "Tester", assignment=" \n ")
    assert scene.starts.assignments == [task, task, ""]


class Page:
    def __init__(self, client: httpx2.Client) -> None:
        self.client = client
        token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
        self.headers = HEADERS | {"X-Officorama-Kennzeichen": token}

    def post(self, path: str, body: object = None) -> tuple[int, str]:
        answer = self.client.post(f"/api/{path}", json=body or {}, headers=self.headers)
        return answer.status_code, answer.json()["detail"] if answer.status_code >= 400 else ""


@contextmanager
def page(starts: Starts | None, *, found: bool = True, team: Team | None = None) -> Generator[Page]:
    world = FakeWorld()
    world.teams.answer = {"hafen": team} if team else {}
    world.offices.answer = (Office("hafen", "Hafen", FOLDER, found=found),)
    world.people.answer = (
        person("p1", role="Spiel"),
        person("p2", role="Grafik", condition=Condition.AWAY),
    )
    sources = replace(world.sources(), starts=starts)
    with running(Building(sources, lambda: NOON)) as (client, _, _):
        yield Page(client)


START, RESUME, SHOW = "bueros/hafen/sitzungen", "personen/p2/fortsetzen", "personen/p1/fenster"
JOIN = "personen/p1/board"


def test_every_button_works_over_http() -> None:
    starts = FakeStarts()
    # Eine Zone, in der kein Rechner steht, der das prüft: Die Uhrzeit kommt an, wie sie ist.
    there = NOON.astimezone(timezone(timedelta(hours=5, minutes=45)))
    starts.talks = (talk("p2", "Grafik"), replace(talk("s-1"), last=there))
    with page(starts) as office:
        choice = office.client.get("/api/bueros/hafen/frueher", params={"rolle": "Spiel"}).json()
        [offered] = choice["sitzungen"]
        assert (offered["id"], offered["titel"]) == ("s-1", "Gespräch s-1")
        assert offered["zeit"] == "2026-12-28T17:45:00+05:45"
        assert offered["modell"] is None
        assert office.post(START, {"rolle": "Tester"}) == (204, "")
        assert office.post(RESUME) == (204, "")
        sonnet = {"modell": "sonnet", "aufwand": "medium"}
        again = {"rolle": "Spiel", "fortsetzen": "s-1", "trotzdem": True, "mit": sonnet}
        assert office.post(START, again) == (204, "")
        shown = office.client.post(f"/api/{SHOW}", headers=office.headers)
        assert (shown.status_code, shown.json()) == (200, {"reiter": None})
        joined = office.client.post(f"/api/{JOIN}", headers=office.headers)
        assert (joined.status_code, joined.json()) == (
            200,
            {"befehl": "claude --resume p1 hafen/p1 Spiel"},
        )
        assert office.post("personen/niemand/board")[0] == 404
        starts.fails = PermissionError()
        assert office.post(JOIN)[0] == 503
    assert [(name, resume) for _, name, resume in starts.started] == [
        (f"Tester ({NAME})", None),
        (f"Grafik ({NAME})", "p2"),
        (f"Spiel ({NAME})", "s-1"),
    ]
    assert starts.models == [PRESET, PRESET, SONNET]


def once(model: str, effort: str) -> object:
    return {"rolle": "Tester", "mit": {"modell": model, "aufwand": effort}}


@pytest.mark.parametrize(
    ("path", "body", "status", "why"),
    [
        (START, {"rolle": "Spiel"}, 428, "läuft hier schon"),
        (START, {"rolle": "Ton & Licht"}, 422, "Rolle"),
        (START, {"rolle": "Regatten"}, 422, "Rolle"),
        (START, once("opus & del", "low"), 422, "Modell"),
        (START, once("opus", "ultra"), 422, "Stufe"),
        (START, {"rolle": "Tester", "fortsetzen": "s-9"}, 404, "nicht mehr da"),
        (START, {"rolle": "Tester", "fortsetzen": "lebt"}, 409, "läuft noch"),
        (START, {"rolle": "Tester", "auftrag": "x" * (LONGEST_TEXT + 1)}, 409, "Auftrag"),
        ("bueros/turm/sitzungen", {"rolle": "Spiel"}, 404, "Büro"),
        ("personen/p9/fortsetzen", {}, 404, "Person"),
        (RESUME, {}, 404, "nicht mehr da"),
        ("personen/p9/fenster", {}, 404, "Person"),
    ],
)
def test_each_refusal_says_why(path: str, body: object, status: int, why: str) -> None:
    starts = FakeStarts()
    starts.live, starts.talks = {"lebt"}, (talk("lebt"),)
    with page(starts) as office:
        given, text = office.post(path, body)
        assert (given, why in text, text[-1]) == (status, True, "."), text
    assert starts.started == []


@pytest.mark.parametrize(
    "shell", ["Ton & del", 'Ton"; calc', "$(calc)", "Ton`n", "%PATH%", "Ton|x", "--resume"]
)
def test_what_a_shell_would_understand_is_neither_offered_nor_started(shell: str) -> None:
    """`ABLAUF.md` schreiben auch Sitzungen. Von dort kommt nichts ungeprüft in einen Befehl."""
    cell = shell.replace("|", "\\|").replace("`", "\\`")
    table = f"|Rolle|Aufgabe|Ordner|\n|---|---|---|\n|Ton|{cell}|docs/ton|\n|{cell}|x|docs/x|"
    jobs = read_procedure(table).jobs
    assert [job.role for job in jobs] == ["Ton", shell]  # Gelesen ist es, wie es dasteht.
    starts = FakeStarts()
    with page(starts, team=Team(jobs=jobs)) as office:
        [hafen] = office.client.get("/api/stand").json()["bueros"]
        [ton] = hafen["rollen"]
        assert (ton["name"], ton["aufgabe"], ton["tisch"]) == ("Ton", shell, None)
        assert ton["ausstattung"] == "ton"
        assert office.post(START, {"rolle": shell})[0] == 422
        asked = office.client.get("/api/bueros/hafen/frueher", params={"rolle": shell})
        assert (asked.status_code, starts.started) == (422, [])
        assert office.post(START, {"rolle": "Ton"}) == (204, "")
    assert starts.started == [(FOLDER, f"Ton ({NAME})", None)]


@pytest.mark.parametrize(
    "body",
    [{}, {"rolle": 5}, {"rolle": "Spiel", "fortsetzen": 5}, {"rolle": "Tester", "auftrag": 5}],
)
def test_a_request_without_sense_starts_nothing(body: object) -> None:
    starts = FakeStarts()
    with page(starts) as office:
        answer = office.client.post(f"/api/{START}", json=body, headers=office.headers)
        assert answer.status_code == 422
        # Ohne Kennzeichen könnte jede fremde Seite im Browser hier Sitzungen starten.
        for path in (START, RESUME, SHOW, JOIN):
            whole = {"rolle": "Tester"}
            assert (
                office.client.post(f"/api/{path}", json=whole, headers=HEADERS).status_code == 403
            )
    assert (starts.started, starts.shown) == ([], [])


@pytest.mark.parametrize(
    ("error", "why"),
    [
        (NoClaudeError(), "Claude Code"),
        (NetworkFolderError(), "Laufwerksbuchstaben"),
        (PermissionError(), "nicht starten"),
        (BoardError(sentence("cards.file_locked", file="board.db")), "board.db"),
    ],
)
def test_what_the_pc_lacks_is_named(error: Exception, why: str) -> None:
    starts = FakeStarts()
    starts.fails = error
    with page(starts) as office:
        status, text = office.post(START, {"rolle": "Tester"})
    assert (status, why in text) == (503, True)


def test_nobody_goes_on_while_it_is_unclear_who_runs() -> None:
    """Dann wirkt auch jeder, der arbeitet, wie gegangen."""
    starts = FakeStarts()
    starts.talks, starts.unclear = (talk("p2", "Grafik"), talk("s-1")), True
    with page(starts) as office:
        asked = office.client.get("/api/bueros/hafen/frueher", params={"rolle": "Spiel"})
        refusals = [
            (asked.status_code, asked.text),
            office.post(RESUME),
            office.post(START, {"rolle": "Tester", "fortsetzen": "s-1"}),
        ]
        assert [(status, "nicht sicher zu lesen" in text) for status, text in refusals] == [
            (503, True)
        ] * 3
        assert office.post(START, {"rolle": "Tester"}) == (204, "")
    assert [resume for _, _, resume in starts.started] == [None]


def test_an_open_window_is_named_as_the_reason() -> None:
    starts = FakeStarts()
    starts.talks, starts.open = (talk("s-1"),), {"s-1"}
    with page(starts) as office:
        status, text = office.post(START, {"rolle": "Tester", "fortsetzen": "s-1"})
    assert (status, "Fenster" in text, starts.started) == (409, True, [])


def test_a_window_that_is_not_there_is_said_so() -> None:
    starts = FakeStarts()
    starts.fails = NoWindowError()
    with page(starts) as office:
        assert office.post(SHOW)[0] == 503


def test_a_folder_that_is_gone_starts_nobody() -> None:
    starts = FakeStarts()
    with page(starts, found=False) as office:
        assert office.post(START, {"rolle": "Tester"})[0] == 409
    assert starts.started == []


def test_without_windows_the_page_learns_why() -> None:
    with page(None) as office:
        for path in (START, SHOW, JOIN):
            status, text = office.post(path, {"rolle": "Tester"})
            assert (status, "nur unter Windows" in text) == (404, True)


@pytest.mark.parametrize("farewell", [None, "Ende"])
def test_real_starts_offer_only_sessions_whose_folder_is_still_there(
    tmp_path: Path, farewell: str | None
) -> None:
    asked: list[str] = []
    waits: list[bool] = [True]

    def there(folder: str) -> bool:
        asked.append(folder)
        return folder == FOLDER

    terminals, orders, post = FakeTerminals(), FakeOrders(), FakeMailboxes()
    board = Board(BoardFile(tmp_path), lambda: NOON)
    launcher = Launcher(
        Steering(post, FakeEnclosures(), lambda: NOON, lambda: "k"),
        terminals,
        orders,
        Running,
        lambda: NOON,
    )
    sessions = [
        EarlierSession("s-1", WORKTREE, NOON, title="Kran"),
        EarlierSession("s-2", FOLDER, NOON, title="Tor"),
        EarlierSession("s-3", FOLDER, NOON, title="Mole"),
    ]
    staff = Staff(PeopleFile(tmp_path), PlacesFile(tmp_path), lambda: NOON, lambda: "p-1")
    assert staff.expect("s-2", "hafen", "Tore", "Spiel") == "p-1"
    starts = SessionStarts(
        launcher,
        lambda _: sessions,
        staff,
        Folders(look=there),
        AccessFiles(tmp_path, "python"),
        lambda: "s-neu",
        lambda office, person: nullcontext(
            [f"{office} {person.id} {person.role}"] if waits else []
        ),
        FakeShelf(GIMP, BLENDER),
        lambda: farewell,
        does=lambda office, role: f"{role} in {office}",
        pass_on=board.pass_on,
    )
    assert [(each.id, each.role) for each in starts.earlier(FOLDER)] == [
        ("s-2", "Spiel"),
        ("s-3", None),
    ]
    assert asked == [WORKTREE, FOLDER]
    assert starts.running() == set()
    starts.start("hafen", FOLDER, PRESET, resume="s-2", role="Spiel")
    # Was sie verpasst hat, wartet schon auf sie.
    assert [[each.text for each in box.letters] for box in post.all()] == [["hafen p-1 Spiel"]]
    waits.clear()
    assert (len(terminals.opened), len(terminals.hidden)) == ((0, 1) if farewell else (1, 0))
    [(_, _, arguments, _, _)] = orders.written
    # Am Board ist sie dieselbe wie im Büro.
    assert arguments[arguments.index("--mcp-config") + 1] == str(tmp_path / "board" / "p-1.json")
    assert "--session-id" not in arguments
    job = tmp_path / "board" / "p-1.rolle.json"
    for role, does in ((None, ""), ("Spiel", "Spiel in hafen")):
        assert starts.board_command("hafen", "p-1", "s-2", role) == (
            f'claude --resume s-2 --mcp-config "{tmp_path / "board" / "p-1.json"}"'
        )
        noted = json.loads(job.read_text(encoding="utf-8"))
        assert noted == {"rolle": role or "", "macht": does, "sprache": "de"}
    with pytest.raises(NoWindowError):
        starts.show("s-2")
    starts.start("hafen", FOLDER, PRESET, "Spiel (Hafen)", role="Spiel", task="Lies.")
    arguments = orders.written[-1][2]
    assert (arguments[:2], arguments[-1]) == (["--session-id", "s-neu"], "Lies.")
    # Auch wer jemanden ablöst, kommt so, wie der Nutzer Terminals will.
    assert (len(terminals.opened), len(terminals.hidden)) == ((0, 2) if farewell else (2, 0))
    assert orders.farewells == ([farewell] * 2 if farewell else [])
    assert "--mcp-config" in arguments
    # Der Einstieg läuft bei jedem Beginn, und er weiß, was ihre Rolle macht.
    assert post.entries[-1][-3:] == (str(tmp_path), "hafen", "p-1")
    noted = json.loads((tmp_path / "board" / "p-1.rolle.json").read_text(encoding="utf-8"))
    assert noted == {"rolle": "Spiel", "macht": "Spiel in hafen", "sprache": "de"}
    # Ohne den Schalter fehlt in den Einstellungen nichts.
    assert post.slims == [{}, {}]
    starts.start("hafen", FOLDER, PRESET, role="Spiel", kept={GIMP, *TOOLS})
    assert post.slims[2] == {"enabledPlugins": {"blender@laden": False}}
    # Ein erster Auftrag ist ein Brief, nie ein Teil des Befehls (ADR 0021).
    wish = 'Bau "den" Kran & teste %PATH%'
    starts.start("hafen", FOLDER, PRESET, role="Spiel", assignment=wish)
    arguments = orders.written[-1][2]
    assert arguments[-1].startswith("Du bist Spiel. Dein erster Auftrag kommt")
    assert not [each for each in arguments if wish in each]
    assert post.all()[-1].letters[-1].text == wish
    starts.start("hafen", FOLDER, PRESET, assignment=wish)
    assert orders.written[-1][2][-1].startswith("Dein erster Auftrag kommt")
    # Wer eben startete, wird gleich erwartet; ging es schief, nicht mehr.
    assert starts.expected("hafen", "Spiel") == NOON

    terminals.fails = OSError("voll")
    with pytest.raises(OSError, match="voll"):
        starts.start("hafen", FOLDER, PRESET, role="Spiel")
    assert starts.expected("hafen", "Spiel") is None


def test_the_fresh_session_has_the_cards_before_it_starts(tmp_path: Path) -> None:
    board, terminals, orders = Desk(tmp_path), FakeTerminals(), FakeOrders()
    steering = Steering(FakeMailboxes(), FakeEnclosures(), lambda: NOON, lambda: "k")
    people, places = PeopleFile(tmp_path), PlacesFile(tmp_path)
    staff = Staff(people, places, lambda: NOON, iter(("p-1", "p-2")).__next__)
    starts = SessionStarts(
        Launcher(steering, terminals, orders, Running, lambda: NOON),
        lambda _: (),
        staff,
        Folders(),
        AccessFiles(tmp_path, "python"),
        iter(("s-1", "s-2")).__next__,
        lambda _, __: nullcontext(()),
        FakeShelf(),
        lambda: None,
        does=lambda _, __: "",
        pass_on=board.board.pass_on,
    )
    number = board.in_column(Column.RUNNING)

    def start() -> None:
        starts.start("hafen", FOLDER, PRESET, "Spiel (Hafen)", role="Spiel", relieves=(GAME,))

    terminals.fails = NetworkFolderError()
    with pytest.raises(NetworkFolderError):
        start()
    assert board.card(number).holder == GAME
    assert starts.expected("hafen", "Spiel") is None
    terminals.fails = None
    start()
    assert board.card(number).holder == Actor("p-2", "Spiel (Hafen)", "Spiel")


@pytest.mark.parametrize("farewell", [None, "Ende"])
def test_who_never_reported_waits_in_the_open_window(tmp_path: Path, farewell: str | None) -> None:
    """Im Hintergrund sagt es ihr Terminal."""
    orders, later = FakeOrders(), NOON + timedelta(seconds=30)
    steering = Steering(FakeMailboxes(), FakeEnclosures(), lambda: NOON, lambda: "k")
    staff = Staff(PeopleFile(tmp_path), PlacesFile(tmp_path), lambda: NOON, lambda: "p-1")
    starts = SessionStarts(
        Launcher(steering, FakeTerminals(), orders, Running, lambda: NOON),
        lambda _: (),
        staff,
        Folders(),
        AccessFiles(tmp_path, "python"),
        lambda: "s-1",
        lambda _, __: nullcontext(()),
        FakeShelf(),
        lambda: farewell,
        does=lambda _, __: "",
        pass_on=Desk(tmp_path).board.pass_on,
    )
    starts.start("hafen", FOLDER, PRESET, "Spiel (Hafen)", role="Spiel")
    # Eben erst: Das Startskript hat sein Schloss vielleicht noch nicht.
    assert starts.waiting(NOON - timedelta(seconds=1)) == {}
    assert starts.waiting(later) == ({} if farewell else {"p-1": FOLDER})
    orders.opened.clear()
    assert starts.waiting(later) == {}


def test_what_a_role_does_is_known_where_it_is_written() -> None:
    office = Office("hafen", "Hafen", FOLDER)
    teams = {"hafen": Team(jobs=(Job("Spiel", "Baut Kräne."),))}
    assert duty((office,), teams, "hafen", "Spiel") == "Baut Kräne."
    assert duty((office,), teams, "hafen", "Grafik") == ""
    assert duty((office,), teams, "verein", "Spiel") == ""
