"""„Dafür jemanden starten“: über echtes HTTP, mit echtem Git und echtem Board (Spec 8)."""

from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from time import sleep
from typing import Any

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.counting import Counting
from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.history import What
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.enlisting import LONGEST_SLUG, branch_for
from officorama.buero.domain.readings import Condition, Office, Person
from officorama.git.adapters.git_grounds import GitGrounds
from officorama.shared.language import Language
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.launch import NoClaudeError
from tests.unit.boards import FOR_GAME, GAME, LEAD, Desk
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.test_app import running
from tests.unit.test_board_web import Site, until
from tests.unit.test_founding import Kept
from tests.unit.test_git_merging import Yard, git
from tests.unit.test_starting import FakeStarts as AnyStarts


class FakeStarts(AnyStarts):
    late: Exception | None = None
    """Scheitert erst, wenn schon feststeht, wer kommt."""

    def start(self, *arguments: object, **options: object) -> None:
        super().start(*arguments, **options)  # pyright: ignore[reportArgumentType]
        if self.late:
            raise self.late


class Pc:
    """Ein Projekt mit Git und Board. Karte 12 hat schon den offenen Branch `karte-12-kran`."""

    def __init__(self, folder: Path) -> None:
        self.yard = Yard(folder / "Hafen")
        self.desk = Desk(folder)
        self.starts = FakeStarts()
        self.world = FakeWorld()
        self.world.people.answer = ()
        self.office = Office("hafen", "Hafen", str(self.yard.folder))
        self.world.offices.answer = (self.office,)
        self.now = NOON
        self.before = self.picture()

    @contextmanager
    def open(self) -> Generator[Site]:
        sources = replace(
            self.world.sources(),
            boards=OfficeBoards(Counting(BoardFile(self.desk.folder)), lambda: NOON),
            starts=self.starts,
            grounds=GitGrounds(),
            attachments=Kept(self.world),
            delivering=Delivering(BoardFile(self.desk.folder), self.desk.clock),
        )
        pace = Pace(publish=0.01, dispatch=0.01)
        with running(Building(sources, lambda: self.now, pace)) as (
            client,
            _,
            _,
        ):
            yield Site(client)

    def picture(self) -> tuple[str, str]:
        folder = self.yard.folder
        return git(folder, "for-each-ref"), git(folder, "worktree", "list", "--porcelain")

    def refuses(self, number: int, status: int = 409, words: str = "", **how: object) -> None:
        """Danach ist niemand gestartet, und Git und Karte sind wie vorher."""
        with self.open() as site:
            answer = site.post(f"karten/{number}/starten", {"trotzdem": False} | how)
        assert (answer.status_code, words in answer.text) == (status, True), answer.text
        assert self.picture() == self.before


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def test_one_click_starts_a_fresh_session_in_its_own_folder(pc: Pc) -> None:
    number = pc.desk.add("Größerer Kran")
    with pc.open() as site:
        assert site.post(f"karten/{number}/starten", {}).status_code == 204
        # Noch ein Klick: Die Karte ist schon unterwegs.
        assert site.post(f"karten/{number}/starten", {"trotzdem": True}).status_code == 409
    folder = pc.yard.folder / ".claude" / "worktrees" / "karte-1-groesserer-kran"
    assert pc.starts.started == [(str(folder), "Spiel (Hafen)", None)]
    assert (folder / ".git").exists()
    [task] = pc.starts.assignments
    assert "Karte: 1 „Größerer Kran“" in task
    assert "Branch karte-1-groesserer-kran" in task
    assert pc.desk.history(number)[-1] is What.DELIVERED
    assert pc.desk.detail(number).entries[-1].who.id == "neu"


def test_who_changes_the_same_files_stands_in_the_task(pc: Pc) -> None:
    """Von Hand geht es trotzdem, wie bei „Nächste Karte geben“ (ADR 0091)."""
    crane = Draft(Texts("Kran", files=("game/hafen/kran.gd",)), Column.NEXT, meant_for=FOR_GAME)
    first, number = (pc.desk.board.create("hafen", crane, USER) for _ in range(2))
    pc.desk.board.take("hafen", first, GAME)
    with pc.open() as site:
        assert site.post(f"karten/{number}/starten", {}).status_code == 204
    [task] = pc.starts.assignments
    assert f"Achtung, hier ist gerade noch jemand: Karte {first} ändert game/hafen/kran.gd." in task


def test_two_clicks_at_once_start_one_session(pc: Pc) -> None:
    number = pc.desk.add()
    with pc.open() as site, ThreadPoolExecutor(2) as both:
        path, body = f"karten/{number}/starten", {"trotzdem": True}
        clicks = [both.submit(site.post, path, body) for _ in range(2)]
        answers = [click.result().status_code for click in clicks]
    assert sorted(answers) == [204, 409]
    assert len(pc.starts.started) == 1
    assert pc.desk.history(number).count(What.DELIVERED) == 1
    refs, worktrees = pc.picture()
    assert (refs.count("karte-1-"), worktrees.count("worktree ")) == (1, 2)


def test_what_an_earlier_session_left_stays_where_it_is(pc: Pc) -> None:
    left = pc.desk.in_column(Column.RUNNING)
    number = pc.desk.add("Steg")
    with pc.open() as site:
        assert site.post(f"karten/{number}/starten", {}).status_code == 204
    assert (pc.desk.card(left).column, pc.desk.card(left).holder) == (Column.RUNNING, GAME)
    assert f"Karte: {left} " not in pc.starts.assignments[0]


def test_the_page_knows_it_is_on_its_way_before_anybody_is_seen(pc: Pc) -> None:
    """Claude Code fragt erst, ob dem Ordner zu trauen ist. So lange gibt es keine Person."""
    number = pc.desk.add()
    with pc.open() as site:
        site.post(f"karten/{number}/starten", {})
        until(lambda: shown(site)["zustellen"]["unterwegs"] == [number])
        assert shown(site)["personen"] == []


def shown(site: Site) -> Any:
    [office] = site.client.get("/api/stand").json()["bueros"]
    return office


def test_a_taken_role_is_a_question_before_anything_is_created(pc: Pc) -> None:
    number = pc.desk.add()
    pc.world.people.answer = (person("a", role="Spiel", condition=Condition.WORKING),)
    pc.refuses(number, 428)
    with pc.open() as site:
        assert site.post(f"karten/{number}/starten", {"trotzdem": True}).status_code == 204
    assert len(pc.starts.started) == 1


@pytest.mark.parametrize("late", [False, True])
def test_when_it_does_not_start_the_card_is_free_and_nothing_is_left(pc: Pc, late: bool) -> None:
    number = pc.desk.add()
    if late:
        pc.starts.late = NoClaudeError()
    else:
        pc.starts.fails = NoClaudeError()
    pc.refuses(number, 503)
    assert (What.WITHDRAWN in pc.desk.history(number)) is late
    pc.starts.late = pc.starts.fails = None
    with pc.open() as site:
        assert site.post(f"karten/{number}/starten", {}).status_code == 204


def test_after_a_start_that_failed_in_its_window_the_next_click_goes_on(pc: Pc) -> None:
    number = pc.desk.add()
    path = f"karten/{number}/starten"
    with pc.open() as site:
        assert site.post(path, {}).status_code == 204
        [(folder, _, _)] = pc.starts.started
        failed = Terminal("k-neu", True, NOON, Trouble.FAILED)
        pc.world.people.answer = (calls(folder, failed),)
        # Das Fenster mit dem Fehler ist noch offen.
        until(lambda: What.WITHDRAWN in pc.desk.history(number))
        until(lambda: shown(site)["zustellen"]["unterwegs"] == [])
        assert site.post(path, {}).status_code == 204
    assert [each[0] for each in pc.starts.started] == [folder, folder]


@pytest.mark.parametrize("seen", [False, True])
def test_who_is_asked_whether_to_trust_the_folder_has_it_alone(pc: Pc, seen: bool) -> None:
    """Auch wenn die Karte inzwischen für eine andere Rolle ist, und auch, bevor das Büro etwas
    von ihr sieht."""
    number = pc.desk.add()
    path = f"karten/{number}/starten"
    with pc.open() as site:
        assert site.post(path, {}).status_code == 204
        [(folder, _, _)] = pc.starts.started
        if seen:
            silent = Terminal("k-neu", True, NOON, Trouble.SILENT)
            pc.world.people.answer = (calls(folder, silent),)
            until(lambda: len(shown(site)["personen"]) == 1)
        pc.desk.board.assign("hafen", number, Meant("Grafik"), USER)
        answer = site.post(path, {})
    assert (answer.status_code, "karte-1-kran" in answer.text) == (409, True), answer.text
    assert len(pc.starts.started) == 1


def test_in_a_visible_window_she_has_card_and_folder_until_it_closes(pc: Pc) -> None:
    """Der Nutzer beantwortet die Frage nach dem Vertrauen erst nach Minuten. Zu sehen ist sie im
    Büro bis dahin nicht."""
    number = pc.desk.add()
    path = f"karten/{number}/starten"
    with pc.open() as site:
        assert site.post(path, {}).status_code == 204
        [(folder, _, _)] = pc.starts.started
        pc.starts.windows = {"neu": folder}
        pc.now += timedelta(minutes=15)
        sleep(0.1)  # Etliche Runden.
        assert pc.desk.history(number)[-1] is What.DELIVERED
        assert site.post(path, {}).status_code == 409
        # Auch nicht für eine andere Rolle.
        pc.desk.board.assign("hafen", number, Meant("Grafik"), USER)
        answer = site.post(path, {})
        assert (answer.status_code, "karte-1-kran" in answer.text) == (409, True), answer.text
        pc.desk.board.assign("hafen", number, Meant("Spiel"), USER)
        pc.starts.windows = {}
        assert site.post(path, {}).status_code == 204
        assert [each[0] for each in pc.starts.started] == [folder, folder]
        pc.now += timedelta(minutes=15)
        until(lambda: pc.desk.history(number)[-1] is What.WITHDRAWN)


@pytest.mark.parametrize("minutes", [1, 3])
def test_a_terminal_that_is_late_may_still_come(pc: Pc, minutes: int) -> None:
    """Nach 15 Sekunden fehlt es, vielleicht ist der PC nur langsam."""
    number = pc.desk.add()
    path = f"karten/{number}/starten"
    with pc.open() as site:
        assert site.post(path, {}).status_code == 204
        [(folder, _, _)] = pc.starts.started
        pc.now += timedelta(minutes=minutes)
        missing = Terminal("k-neu", None, NOON, Trouble.MISSING)
        pc.world.people.answer = (calls(folder, missing),)
        until(lambda: len(shown(site)["personen"]) == 1)
        pc.desk.board.assign("hafen", number, Meant("Grafik"), USER)
        assert site.post(path, {}).status_code == (409 if minutes == 1 else 204)


def calls(folder: str, terminal: Terminal) -> Person:
    waiting = Condition.WAITING_FOR_USER
    return person("neu", folder=folder, role="Spiel", condition=waiting, terminal=terminal)


def test_somebody_else_got_the_card_in_the_meantime(
    pc: Pc, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = pc.desk.add()

    def taken(*_: object) -> bool:
        return False

    monkeypatch.setattr(Delivering, "deliver", taken)
    pc.refuses(number)
    assert pc.starts.started == []


def test_only_a_card_that_waits_for_a_role_can_have_somebody(pc: Pc) -> None:
    first = pc.desk.add()
    for number in (
        pc.desk.add(meant_for=None),
        pc.desk.add(meant_for=Meant("Weiter am Spiel", GAME.id)),
        pc.desk.add_before(Meant("Prüfer")),  # Seit TB-170 entsteht keine neue mehr.
        pc.desk.add(needs=(first,)),
        pc.desk.in_column(Column.CHECKING),
        99,
    ):
        pc.refuses(number, words="Als Nächstes")
    assert pc.starts.started == []


def test_a_card_with_unfinished_work_names_its_branch(pc: Pc) -> None:
    for _ in range(11):
        pc.desk.add()
    pc.refuses(pc.desk.add(), words="karte-12-kran")


def test_the_lead_is_called_as_in_this_office(pc: Pc) -> None:
    """Die Karte ist noch aus einem Büro mit der anderen Sprache."""
    number = pc.desk.add(meant_for=Meant("Lead"))
    pc.world.offices.answer = (replace(pc.office, language=Language.GERMAN),)
    with pc.open() as site:
        assert site.post(f"karten/{number}/starten", {}).status_code == 204
    assert pc.starts.places == [("hafen", "Leitung")]


def test_a_branch_name_says_card_and_title_in_plain_letters() -> None:
    assert branch_for(12, "Größerer Kran: süß!") == "karte-12-groesserer-kran-suess"
    assert branch_for(3, "../..\\ & „“ 漢字") == "karte-3"
    assert branch_for(4, "Café") == "karte-4-cafe"
    long = branch_for(5, "Der Kran hält die Kiste auch über dem Wasser fest")
    assert long == "karte-5-der-kran-haelt-die-kiste-auch"
    assert len(long) <= LONGEST_SLUG + len("karte-5")


def test_the_demo_does_it_too() -> None:
    sources, clock = demo(clock=lambda: 62.0)
    assert sources.board
    assert sources.grounds
    number = next(
        card.number
        for card in sources.board.look("mondhafen").contents.cards.values()
        if card.column is Column.NEXT
    )
    sources.board.assign("mondhafen", number, FOR_GAME, LEAD)
    ground = sources.grounds.lay("D:\\Hafen", "karte-1", lambda _: False)
    sources.grounds.clear(ground)
    assert ground.folder == "D:\\Hafen\\.claude\\worktrees\\karte-1"
    building = Building(sources, clock)
    assert building.enlisting
    # Wer hier startet, ist gleich da.
    assert not building.starting.is_waiting("neu")
