"""Übergeben und frisch weitermachen: was noch fehlt, und jeder Knopf mit jeder Absage."""

from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import datetime, timedelta
from threading import Barrier, BrokenBarrierError
from typing import Any

import pytest

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import Handed, Held
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.tally import EMPTY, Tally
from officorama.buero.application.building import Building
from officorama.buero.application.commands import Commands
from officorama.buero.application.relieving import Relieving
from officorama.buero.application.starting import Starting
from officorama.buero.domain.crew import Change, OfficeRoles
from officorama.buero.domain.models import OfficeModels, as_it_runs
from officorama.buero.domain.readings import (
    Checkout,
    Condition,
    Desk,
    Office,
    Person,
    Relief,
    Safety,
)
from officorama.buero.domain.relieving import (
    AlreadyAskedError,
    AlreadyRelievedError,
    NotAskedError,
    NotReadyError,
    NotRelievableError,
    Progress,
    Stage,
)
from officorama.buero.domain.roles import role_by_words
from officorama.buero.domain.starting import RoleTakenError, first_task
from officorama.buero.domain.state import Readings, State, assemble
from officorama.buero.ports.reliefs import Reliefs
from officorama.buero.ports.roles import UnknownPersonError
from officorama.git.domain.repository import Commit, Repository, Worktree
from officorama.shared.language import sentence
from officorama.sitzungen.domain.journal import UsedModel
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.launch import NetworkFolderError
from officorama.steuerung.domain.models import PRESET, ModelChoice
from officorama.steuerung.domain.post import NotSteerableError
from officorama.team.domain.team import Job, Role, Team
from tests.unit.language import german
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.test_app import running
from tests.unit.test_starting import FakeStarts, Page

CRANE = "D:\\Hafen\\.claude\\worktrees\\kran"
MAIN_TREE = Worktree("D:/Hafen", main=True)
CRANE_TREE = Worktree("D:/Hafen/.claude/worktrees/kran")
TEXT = "Schreib bitte deine Übergabe."
ASKED = NOON
SONNET = ModelChoice("sonnet", "medium")
SOMEBODY = Actor("jemand", "Bilder", "Grafik")


def minutes(count: float) -> datetime:
    return NOON + timedelta(minutes=count)


def commit(minute: float, *docs: str) -> Commit:
    return Commit(f"c{minute}", minutes(minute), f"Commit {minute}", docs)


ME = Actor("alt", "Spiel (Hafen)", "Spiel")


def handed(minute: float) -> Tally:
    """Sie hat für ihre Rolle übergeben, in einem Büro, in dem noch `AUFGABEN.md` gilt."""
    return replace(EMPTY, handed=(Handed(ME, minutes(minute)),))


class Scene(Reliefs):
    """Ein Büro, in dem die Quellen sagen, was der Test hinlegt. Merkt sich Ablösungen selbst."""

    def __init__(self) -> None:
        self.now = ASKED
        self.office = Office("hafen", "Hafen", "D:\\Hafen")
        self.team = Team(
            roles=(Role("Spiel", "spiel"), Role("Grafik", "grafik")),
            jobs=(Job("Spiel", ""), Job("Grafik", ""), Job("Prüfer", "")),
        )
        self.old = person(
            "alt",
            name="Spiel (Hafen)",
            role="Spiel",
            desk=Desk.GAME,
            condition=Condition.FREE,
            since=minutes(-10),
            folder=CRANE,
            steerable=True,
            mailbox="k-1",
        )
        self.others: tuple[Person, ...] = ()
        self.commits: tuple[Commit, ...] = ()
        self.trees: tuple[Worktree, ...] = (MAIN_TREE, CRANE_TREE)
        self.git: datetime | None = minutes(60)
        """Wann Git zuletzt antwortete; `None`, wenn noch nie."""
        self.copied: frozenset[str] = frozenset()
        """Büros, in deren Projekt die Kopie des Boards liegt."""
        self.board: Tally = EMPTY
        self.full = False
        """Auf der Platte ist kein Platz mehr."""
        self.post = FakeMailboxes()
        self.post.reports("k-1", session="s-1")
        self.starts = FakeStarts()
        self.during: Callable[[], object] = lambda: None
        steering = Steering(self.post, FakeEnclosures(), lambda: self.now, lambda: "geheim")
        self.commands = Commands(steering, lambda: (self.office,), self.people)
        starting = Starting(
            self.starts,
            lambda: (self.office,),
            self.people,
            lambda: {"hafen": self.team},
            lambda: self.now,
        )
        self.relieving = Relieving(self, self.commands, starting, self.state, lambda: self.now)

    def relief(self, person: str) -> Relief | None:
        if person != self.old.id:
            raise UnknownPersonError
        return self.old.relief

    def note_relief(self, person: str, relief: Relief | None) -> None:
        if self.full:
            raise PermissionError
        self.old = replace(self.old, relief=relief, role="Spiel")
        if self.old.relieved:
            self.old = replace(self.old, role=None, desk=Desk.FREE_1)

    def people(self) -> tuple[Person, ...]:
        return (replace(self.old, letters=self.post.boxes["k-1"].letters), *self.others)

    def state(self) -> State:
        checkout = Checkout(Repository(self.git, self.trees, self.commits)) if self.git else None
        readings = Readings(
            offices=(self.office,),
            people=self.people(),
            teams={"hafen": self.team},
            checkouts={"hafen": checkout} if checkout else {},
            boards={"hafen": self.board},
            safety=Safety(copied=self.copied),
        )
        return assemble(self.now, readings, ())

    @property
    def progress(self) -> Progress | None:
        return self.state().offices[0].members[0].relief

    @property
    def missing(self) -> list[str]:
        assert self.progress
        assert (self.progress.stage is Stage.WAITING) == bool(self.progress.missing)
        return [german(each) for each in self.progress.missing]

    def arrives(self, minute: float = 1) -> None:
        [letter] = self.post.boxes["k-1"].letters
        delivered = replace(letter, delivered=minutes(minute))
        self.post.reports("k-1", letters=(delivered,))

    def hands_over(self) -> None:
        self.board = handed(2)
        self.commits = (commit(-30, "spiel/KRAN.md"),)

    def is_done(self) -> None:
        """Sie hat alles getan, worum der Nutzer sie bat."""
        self.hands_over()
        self.arrives()
        self.old = replace(self.old, condition=Condition.FREE, since=minutes(3))


@pytest.fixture
def scene() -> Scene:
    return Scene()


@pytest.fixture
def asked(scene: Scene) -> Scene:
    scene.board = handed(-60)
    scene.relieving.ask("alt", TEXT)
    return scene


@pytest.fixture
def ready(asked: Scene) -> Scene:
    asked.is_done()
    asked.now = minutes(4)
    return asked


# Schritt 1: die Bitte


def test_asking_writes_the_message_and_nothing_else(scene: Scene) -> None:
    assert scene.progress is None
    scene.relieving.ask("alt", TEXT)
    [letter] = scene.post.boxes["k-1"].letters
    assert letter.text == TEXT
    assert scene.old.relief == Relief(ASKED, letter.id, "Spiel")
    assert (scene.old.role, scene.old.desk, scene.starts.started) == ("Spiel", Desk.GAME, [])


def test_a_second_click_does_not_ask_again(asked: Scene) -> None:
    with pytest.raises(AlreadyAskedError):
        asked.relieving.ask("alt", TEXT)
    assert len(asked.post.boxes["k-1"].letters) == 1


@pytest.mark.parametrize(
    "values",
    [
        {"role": None},
        {"role": "Regatten"},  # Damit startet dieses Team niemanden.
    ],
)
def test_without_a_handover_to_check_there_is_nothing_to_ask(
    scene: Scene, values: dict[str, str | None]
) -> None:
    scene.old = replace(scene.old, name="Kräne", role=values["role"])
    with pytest.raises(NotRelievableError):
        scene.relieving.ask("alt", TEXT)
    assert scene.post.boxes["k-1"].letters == ()


def test_before_git_answered_nobody_is_asked(scene: Scene) -> None:
    scene.git = None
    with pytest.raises(NotRelievableError):
        scene.relieving.ask("alt", TEXT)


def test_somebody_the_office_did_not_start_cannot_be_asked(scene: Scene) -> None:
    scene.old = replace(scene.old, steerable=False, mailbox=None)
    with pytest.raises(NotSteerableError):
        scene.relieving.ask("alt", TEXT)
    assert scene.old.relief is None


def test_what_cannot_be_remembered_is_not_asked_either(scene: Scene) -> None:
    scene.full = True
    with pytest.raises(PermissionError):
        scene.relieving.ask("alt", TEXT)
    assert (scene.old.relief, scene.post.boxes["k-1"].letters) == (None, ())


# Schritt 2: was noch fehlt


def test_the_message_has_to_arrive_and_to_be_answered_first(asked: Scene) -> None:
    """Frei und alles committet war sie schon vorher. Das zählt nicht."""
    assert asked.missing == ["Deine Nachricht ist noch nicht angekommen."]
    asked.arrives()
    assert asked.missing == ["Spiel (Hafen) hat mit deiner Nachricht noch nicht begonnen."]
    asked.old = replace(asked.old, since=minutes(2))
    assert asked.missing == []


def test_a_message_long_gone_from_the_list_has_arrived(asked: Scene) -> None:
    asked.post.reports("k-1", letters=())
    assert asked.missing == ["Spiel (Hafen) hat mit deiner Nachricht noch nicht begonnen."]
    asked.old = replace(asked.old, since=minutes(2))
    assert asked.missing == []


@pytest.mark.parametrize(
    ("condition", "approval", "reason"),
    [
        (Condition.WORKING, False, "Spiel (Hafen) arbeitet noch."),
        (Condition.WAITING_FOR_USER, False, "Spiel (Hafen) wartet auf deine Antwort."),
        (Condition.WAITING_FOR_USER, True, "Spiel (Hafen) wartet auf deine Freigabe."),
        (Condition.ON_HOLD, False, "Spiel (Hafen) steht auf Hold."),
    ],
)
def test_it_waits_until_she_is_free(
    ready: Scene, condition: Condition, approval: bool, reason: str
) -> None:
    ready.old = replace(ready.old, condition=condition, needs_approval=approval)
    assert ready.missing == [reason]
    with pytest.raises(NotReadyError) as refused:
        ready.relieving.start("alt")
    assert (german(refused.value.why), ready.starts.started) == (reason, [])


def test_a_missing_handover_is_named(ready: Scene) -> None:
    ready.board = EMPTY
    ready.commits = (commit(2, "spiel/KRAN.md"),)
    assert ready.missing == ["Am Board steht noch keine Übergabe."]


def test_an_old_handover_is_named(ready: Scene) -> None:
    ready.board = handed(-30)
    ready.commits = (commit(2, "spiel/KRAN.md"),)
    assert ready.missing == ["Nach der Übergabe kam noch ein Commit. Sie muss neuer sein."]
    ready.commits = (commit(2.5, "spiel/A.md"), *ready.commits)
    assert ready.missing == ["Nach der Übergabe kamen noch 2 Commits. Sie muss neuer sein."]


def test_what_is_not_committed_is_named(ready: Scene) -> None:
    ready.trees = (MAIN_TREE, replace(CRANE_TREE, changed=2))
    assert ready.missing == [
        "Spiel (Hafen) hat im Worktree kran 2 Änderungen noch nicht committet."
    ]


def test_commits_without_a_push_do_not_hold_her_up(ready: Scene) -> None:
    ready.trees = (MAIN_TREE, replace(CRANE_TREE, unpushed=3))
    assert ready.missing == []


def test_in_a_shared_folder_only_her_own_files_count(ready: Scene) -> None:
    ready.old = replace(ready.old, folder="D:\\Hafen")
    ready.others = (person("bild", role="Grafik", folder="D:\\Hafen\\modelle"),)
    ready.trees = (replace(MAIN_TREE, changed=3, docs=("grafik/A.md", "Spiel/KRAN.md")),)
    assert ready.missing == ["Spiel (Hafen) hat im Hauptordner eine Änderung noch nicht committet."]
    ready.trees = (replace(MAIN_TREE, changed=2, docs=("grafik/A.md",)),)
    progress = ready.progress
    assert progress
    assert progress.hint
    assert (progress.stage, progress.folder) == (Stage.READY, None)
    assert german(progress.hint) == (
        "In ihrem Ordner sind noch 2 Änderungen nicht committet, die auch von anderen sein können."
    )
    # Ist sonst niemand mehr da, kann es nur ihre Arbeit sein.
    ready.others = (replace(ready.others[0], condition=Condition.AWAY),)
    assert len(ready.missing) == 1


def test_the_copy_of_the_board_the_office_wrote_itself_holds_nobody_up(ready: Scene) -> None:
    """Sie committet niemand für das Büro, und es schreibt sie jederzeit neu."""
    ready.old = replace(ready.old, folder="D:\\Hafen")
    ready.trees = (replace(MAIN_TREE, changed=1, docs=("team/BOARD.md",)),)
    assert len(ready.missing) == 1
    ready.copied = frozenset({"hafen"})
    assert ready.missing == []
    ready.trees = (replace(MAIN_TREE, changed=2, docs=("team/BOARD.md", "spiel/KRAN.md")),)
    assert ready.missing == ["Spiel (Hafen) hat im Hauptordner eine Änderung noch nicht committet."]
    ready.git = None
    assert ready.missing == ["Ob die Übergabe geschrieben ist, lässt sich gerade nicht prüfen."]


def test_git_must_have_looked_after_she_was_done(ready: Scene) -> None:
    ready.git = minutes(2.5)
    unchecked = "Ob Spiel (Hafen) alles gesichert hat, wird noch geprüft."
    assert ready.missing == [unchecked]
    ready.git = None
    assert ready.missing == ["Ob die Übergabe geschrieben ist, lässt sich gerade nicht prüfen."]


def test_whoever_closed_the_terminal_after_the_handover_can_still_be_relieved(
    ready: Scene,
) -> None:
    ready.old = replace(
        ready.old, condition=Condition.AWAY, steerable=False, mailbox=None, folder="D:\\Weg"
    )
    ready.post.reports("k-1", letters=())
    assert ready.missing == []
    ready.relieving.start("alt")
    assert [folder for folder, _, _ in ready.starts.started] == ["D:\\Hafen"]


def test_with_a_board_the_handover_belongs_on_every_card(ready: Scene) -> None:
    ready.commits = ()
    me, done, mine = ME, minutes(2), (Handed(ME, minutes(2)),)
    ready.board = Tally(0, {}, 0, 1, (Held(12, me, done), Held(13, me, None)), mine)
    assert ready.missing == ["An Karte 13 steht noch keine Übergabe."]
    ready.board = replace(ready.board, held=(Held(12, me, done), Held(13, me, done)))
    assert ready.missing == []


def test_an_old_handover_on_one_card_is_not_hidden_by_a_new_one_on_another(ready: Scene) -> None:
    me = ME
    ready.commits = (commit(-30, "spiel/KRAN.md"),)
    cards = Held(12, me, minutes(-300)), Held(13, me, minutes(2)), Held(14, SOMEBODY, minutes(-9))
    ready.board = Tally(0, {}, 0, 1, cards, (Handed(me, minutes(2)),))
    assert ready.missing == ["Die Übergabe an Karte 12 ist älter als deine Bitte."]
    with pytest.raises(NotReadyError):
        ready.relieving.start("alt")
    # Wer gegangen ist, schreibt keine neue mehr. Darauf zu warten, hülfe niemandem.
    ready.old = replace(ready.old, condition=Condition.AWAY)
    assert ready.missing == []


# Schritt 3: die frische Sitzung


def test_the_fresh_session_goes_on_with_the_same_role_model_and_folder(ready: Scene) -> None:
    ready.office = replace(ready.office, models=OfficeModels(roles={"Spiel": SONNET}))
    ready.old = replace(ready.old, model=UsedModel("claude-opus-5-6", "high", NOON))
    ready.relieving.start("alt")
    assert ready.starts.started == [(CRANE, "Spiel (Hafen)", None)]
    assert ready.starts.places == [("hafen", "Spiel")]  # So kommt sie mit ihrer Rolle ans Board.
    assert ready.starts.models == [ModelChoice("claude-opus-5-6", "high")]
    assert ready.starts.tasks == [
        "Du bist Spiel. Mach dort weiter, wo deine Übergabe aufhört. Sie steht im Einstieg vom "
        "Board."
    ]
    assert ready.starts.relieved == [(Actor("alt", ready.old.name, "Spiel"),)]


def test_the_user_may_choose_another_model(ready: Scene) -> None:
    ready.relieving.start("alt", SONNET)
    assert ready.starts.models == [SONNET]


def test_the_old_session_stays_without_a_role_and_may_be_closed(ready: Scene) -> None:
    ready.relieving.start("alt")
    assert (ready.old.role, ready.old.condition) == (None, Condition.FREE)
    progress = ready.progress
    assert progress
    assert progress.hint
    assert (progress.stage, progress.since) == (Stage.RELIEVED, minutes(4))
    assert "Worktree kran, behalte ihn" in german(progress.hint)
    for again in (ready.relieving.start, ready.relieving.cancel):
        with pytest.raises(AlreadyRelievedError):
            again("alt")
    with pytest.raises(AlreadyAskedError):
        ready.relieving.ask("alt", TEXT)
    assert len(ready.starts.started) == 1


def test_in_the_main_folder_there_is_no_worktree_to_keep(ready: Scene) -> None:
    ready.old = replace(ready.old, folder="D:\\Hafen")
    ready.relieving.start("alt")
    assert ready.progress
    assert ready.progress.hint is None


def test_never_two_at_once_in_one_role(ready: Scene) -> None:
    """Erst gibt die alte die Rolle ab, dann startet die neue."""
    roles: list[str | None] = []

    class Watching(FakeStarts):
        def start(self, *_: object, **__: object) -> None:
            roles.append(ready.old.role)

    ready.starts.__class__ = Watching
    ready.relieving.start("alt")
    assert roles == [None]


def at_once(scene: Scene, click: Callable[[], None]) -> list[type[Exception] | None]:
    """Zwei Klicks, die beide nachsehen, bevor einer etwas ändert, wenn man sie lässt."""
    both = Barrier(2)
    look = scene.relief

    def looks(person: str) -> Relief | None:
        found = look(person)
        with suppress(BrokenBarrierError):
            both.wait(0.2)
        return found

    scene.relief = looks  # pyright: ignore[reportAttributeAccessIssue]
    with ThreadPoolExecutor(2) as threads:
        clicks = [threads.submit(click), threads.submit(click)]
        failed = [each.exception() for each in clicks]
    return [type(each) if isinstance(each, Exception) else None for each in failed]


def test_two_clicks_at_the_same_moment_count_once(scene: Scene) -> None:
    failed = at_once(scene, lambda: scene.relieving.ask("alt", TEXT))
    assert sorted(failed, key=str) == [AlreadyAskedError, None]
    assert len(scene.post.boxes["k-1"].letters) == 1
    scene.is_done()
    failed = at_once(scene, lambda: scene.relieving.start("alt"))
    assert sorted(failed, key=str) == [AlreadyRelievedError, None]
    assert (len(scene.starts.started), scene.old.role) == (1, None)


def test_a_second_session_in_that_role_needs_a_yes(ready: Scene) -> None:
    ready.others = (person("zweite", role="Spiel"),)
    with pytest.raises(RoleTakenError):
        ready.relieving.start("alt")
    assert (ready.old.role, ready.starts.started) == ("Spiel", [])
    ready.relieving.start("alt", anyway=True)
    assert len(ready.starts.started) == 1


def test_a_role_renamed_or_hidden_meanwhile_starts_under_its_present_name(ready: Scene) -> None:
    ready.old = replace(ready.old, role="Bau", condition=Condition.AWAY)
    changed = (Change("Spiel", "Bau", ""),)
    ready.office = replace(ready.office, roles=OfficeRoles(changed=changed, hidden=("Bau",)))
    roles, jobs = (Role("Bau", "spiel"),), (Job("Bau", ""), Job("Grafik", ""))
    ready.team = replace(ready.team, roles=roles, jobs=jobs)
    assert ready.old.relief
    assert ready.old.relief.role == "Spiel"  # Erst die nächste Runde trägt es nach.
    ready.relieving.start("alt")
    assert ready.starts.started == [(CRANE, "Bau (Hafen)", None)]
    assert ready.starts.places == [("hafen", "Bau")]


def test_if_nobody_starts_she_keeps_her_role(ready: Scene) -> None:
    ready.starts.fails = NetworkFolderError()
    with pytest.raises(NetworkFolderError):
        ready.relieving.start("alt")
    assert (ready.old.role, ready.progress and ready.progress.stage) == ("Spiel", Stage.READY)
    ready.starts.fails = None
    ready.relieving.start("alt")
    assert len(ready.starts.started) == 1


def test_what_cannot_be_remembered_starts_nobody(ready: Scene) -> None:
    """Sonst hätten nach einem Neustart des Büros beide die Rolle."""
    ready.full = True
    with pytest.raises(PermissionError):
        ready.relieving.start("alt")
    assert (ready.old.role, ready.starts.started) == ("Spiel", [])


def test_without_a_request_nobody_is_relieved(scene: Scene) -> None:
    with pytest.raises(NotAskedError):
        scene.relieving.start("alt")


def test_the_state_may_lag_behind_the_request(ready: Scene) -> None:
    """Im Stand steht die Bitte erst nach der nächsten Lesung."""
    before = replace(ready.old, relief=None)
    now = ready.old.relief
    ready.old = before
    ready.relief = lambda person: now  # pyright: ignore[reportAttributeAccessIssue]
    with pytest.raises(NotReadyError) as refused:
        ready.relieving.start("alt")
    assert german(refused.value.why) == "Sie ist noch nicht so weit."


# Der Nutzer bricht ab


def test_cancelling_takes_the_message_back(asked: Scene) -> None:
    asked.relieving.cancel("alt")
    assert (asked.old.relief, asked.post.boxes["k-1"].letters) == (None, ())
    asked.relieving.cancel("alt")  # Ein zweiter Klick ändert nichts.
    with pytest.raises(NotAskedError):
        asked.relieving.start("alt")


def test_cancelling_works_after_the_session_ended_too(ready: Scene) -> None:
    ready.old = replace(ready.old, condition=Condition.AWAY, steerable=False, mailbox=None)
    ready.relieving.cancel("alt")
    assert (ready.old.relief, ready.old.role) == (None, "Spiel")


def test_taking_back_the_message_in_the_card_cancels_as_well(asked: Scene) -> None:
    letter = asked.old.relief and asked.old.relief.letter
    asked.relieving.withdrawn("alt", "eine-andere")
    assert asked.old.relief
    asked.relieving.withdrawn("alt", letter or "")
    assert asked.old.relief is None
    asked.relieving.withdrawn("alt", letter or "")


def test_whoever_is_not_here_cannot_be_asked(scene: Scene) -> None:
    for ask in (lambda: scene.relieving.ask("weg", TEXT), lambda: scene.relieving.start("weg")):
        with pytest.raises(UnknownPersonError):
            ask()


def test_in_an_office_that_was_closed_nobody_is_asked(scene: Scene) -> None:
    scene.old = replace(scene.old, office="turm")
    scene.others = (person("zweite"),)
    with pytest.raises(UnknownPersonError):
        scene.relieving.ask("alt", TEXT)


# Über echtes HTTP


@contextmanager
def page(scene: Scene) -> Generator[Page]:
    world = FakeWorld()

    def read_again() -> None:
        world.people.answer = scene.people()
        checkout = Checkout(Repository(minutes(60), scene.trees, scene.commits))
        world.checkouts.answer = {"hafen": checkout}
        world.boards.answer = {"hafen": scene.board}

    world.people.before = read_again
    world.offices.answer = (scene.office,)
    world.teams.answer = {"hafen": scene.team}
    steering = Steering(scene.post, FakeEnclosures(), lambda: scene.now, lambda: "geheim")
    sources = replace(world.sources(), starts=scene.starts, reliefs=scene, controls=steering)
    with running(Building(sources, lambda: scene.now)) as (client, _, _):
        yield Page(client)


def shown(page: Page, step: str | None) -> dict[str, Any]:
    """Die alte Sitzung im Stand, sobald ihre Ablösung so weit ist."""
    for _ in range(400):
        [office] = page.client.get("/api/stand").json()["bueros"]
        old = office["personen"][0]
        if (old["abloesung"] or {"schritt": None})["schritt"] == step:
            return old
    raise AssertionError(step)


def known(page: Page, *, written: datetime, people: int) -> None:
    """Wartet, bis der Stand diese Übergabe und so viele Personen kennt."""
    for _ in range(400):
        [office] = page.client.get("/api/stand").json()["bueros"]
        there = office["personen"]
        if there[0]["uebergabe"]["zeit"] == written.isoformat() and len(there) == people:
            return
    raise AssertionError(written)


ASK, CANCEL, START = (
    f"personen/alt/{path}" for path in ("uebergeben", "uebergeben/abbrechen", "abloesen")
)


def test_every_step_works_over_http_and_each_refusal_says_why(scene: Scene) -> None:
    scene.board = handed(-60)
    with page(scene) as office:
        assert office.post(START) == (409, "Die Übergabe ist abgebrochen. Beginne sie noch einmal.")
        assert office.post(ASK, {"text": " "})[0] == 422
        assert office.post(ASK, {"text": TEXT}) == (204, "")
        assert office.post(ASK, {"text": TEXT}) == (409, "Sie übergibt schon.")
        old = shown(office, "wartet")
        assert old["abloesung"] == {
            "schritt": "wartet",
            "seit": "2026-12-28T12:00:00+00:00",
            "fehlt": ["Deine Nachricht ist noch nicht angekommen."],
            "hinweis": None,
            "mit": {"modell": "opus", "aufwand": "xhigh"},
        }
        assert office.post(START) == (409, "Deine Nachricht ist noch nicht angekommen.")
        assert office.post(CANCEL) == (204, "")
        assert shown(office, None)["rolle"] == "Spiel"

        # Dieselbe Bitte noch einmal, und der Nutzer zieht sie in der Karte zurück.
        assert office.post(ASK, {"text": TEXT}) == (204, "")
        letter = shown(office, "wartet")["post"][0]["id"]
        assert office.post(f"personen/alt/nachrichten/{letter}/zurueckziehen") == (204, "")
        shown(office, None)

        assert office.post(ASK, {"text": TEXT}) == (204, "")
        # Jede Quelle liest für sich. Kennt die Seite die Übergabe noch nicht, wenn sonst alles
        # getan ist, zeigt sie kurz „bereit“ und lehnt ab, sobald der Commit da ist.
        scene.hands_over()
        scene.others = (person("zweite", role="Spiel"),)
        known(office, written=minutes(2), people=2)
        scene.is_done()
        shown(office, "bereit")
        assert office.post(START) == (428, "Mit dieser Rolle läuft hier schon eine Session.")
        chosen = {"modell": "sonnet", "aufwand": "medium"}
        wrong = {"trotzdem": True, "mit": chosen | {"modell": "opus & del"}}
        assert office.post(START, wrong)[0] == 422
        scene.starts.fails = PermissionError()
        again = {"trotzdem": True, "mit": chosen}
        assert office.post(START, again) == (503, "Die frische Session ließ sich nicht starten.")
        assert shown(office, "bereit")["rolle"] == "Spiel"
        # Ohne das Board bliebe sie auf ihren Karten sitzen, darum startet dann auch niemand.
        scene.starts.fails = BoardError(sentence("cards.file_locked", file="board.db"))
        assert office.post(START, again) == (503, "board.db ist gerade gesperrt.")
        assert shown(office, "bereit")["rolle"] == "Spiel"
        scene.starts.fails = None
        assert office.post(START, again) == (204, "")
        assert shown(office, "abgeloest")["rolle"] is None
        assert office.post(START, again) == (
            409,
            "Für diese Session macht schon eine frische weiter.",
        )
    assert scene.starts.models == [SONNET]


def test_what_is_not_possible_or_not_saved_is_said(scene: Scene) -> None:
    scene.full = True
    with page(scene) as office:
        assert office.post(ASK, {"text": TEXT}) == (503, "Das ließ sich gerade nicht speichern.")
        assert office.post("personen/weg/uebergeben", {"text": TEXT})[0] == 404
    scene.old, scene.full = replace(scene.old, role=None), False
    with page(scene) as office:
        status, why = office.post(ASK, {"text": TEXT})
        assert (status, "kennt das Büro keine Übergabe" in why) == (409, True)


def test_withdrawing_works_where_nobody_can_be_relieved() -> None:
    world = FakeWorld()
    with running(Building(world.sources(), lambda: NOON)) as (client, _, _):
        office = Page(client)
        assert office.post("personen/p1/nachrichten/1/zurueckziehen")[0] == 409
        assert office.post("personen/p1/uebergeben", {"text": TEXT})[0] == 404


# Womit sie startet


@pytest.mark.parametrize(
    ("used", "chosen", "starts"),
    [
        (None, SONNET, SONNET),
        (("claude-opus-5-6", "xhigh"), PRESET, PRESET),
        (("claude-opus-5-6", None), PRESET, PRESET),
        (("claude-opus-5-6", "low"), PRESET, ModelChoice("opus", "low")),
        (("claude-sonnet-5-6", "high"), PRESET, ModelChoice("claude-sonnet-5-6", "high")),
        (
            ("claude-sonnet-4-6", "low"),
            ModelChoice("claude-sonnet-4-6[1m]", "low"),
            ModelChoice("claude-sonnet-4-6[1m]", "low"),
        ),
        (("<synthetic>", "low"), SONNET, SONNET),
        (("claude-opus-5-6", "ultra"), PRESET, PRESET),
    ],
)
def test_it_starts_with_what_really_runs(
    used: tuple[str, str | None] | None, chosen: ModelChoice, starts: ModelChoice
) -> None:
    assert as_it_runs(UsedModel(*used, NOON) if used else None, chosen) == starts


def test_the_first_task_names_a_role_the_office_understands() -> None:
    assert role_by_words([first_task("Spiel")]) == "Spiel"
    assert not set(first_task("Ton und Musik")) & set('"&%\n')
