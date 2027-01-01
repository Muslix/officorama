"""Zusammenführen auf Knopfdruck: über echtes HTTP, mit echtem Git, echter Gegenstelle und echtem
Board (Spec 3.4)."""

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column
from officorama.board.domain.history import What
from officorama.board.domain.refusals import BoardError
from officorama.buero.adapters import demo_merging
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_desks import OfficeDesks
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.project_git import ProjectGit
from officorama.buero.adapters.project_merging import ProjectMerging
from officorama.buero.adapters.wire_git import MOST_FILES
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.connection import OfficeConnection
from officorama.buero.domain.merging import OfficeMerging
from officorama.buero.domain.readings import Condition, Office
from officorama.buero.ports.merging import Merger
from officorama.git.adapters.git_project import GitProject
from officorama.git.application.desks import Desks
from officorama.git.application.following import RepositoryFollower
from officorama.git.application.merging import Course, Merging
from officorama.git.application.passing_keyring import PassingKeyring
from officorama.git.domain.merging import Failure, Landing, Merged, MergeError, Wanted
from officorama.git.domain.refusals import ForgeError
from officorama.git.domain.remote import Remote, Service
from officorama.git.domain.requests import Desk as Requests
from officorama.git.domain.requests import PullRequest
from officorama.shared.language import sentence
from tests.unit import boards
from tests.unit.offices import FakeWorld, person
from tests.unit.proposing import proposing
from tests.unit.repo import BEGIN
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_git_merging import GREEN, PYTHON, Crash, Dying, Yard, git
from tests.unit.test_wire import differences, example

CARD = 12
PATH = f"karten/{CARD}/zusammenfuehren"
LOOK = "/api/bueros/<id>/karten/<nr>/zusammenfuehren`"
RED = f"{PYTHON} -c \"print('Szene kaputt'); raise SystemExit(1)\""
PAGE = "https://github.com/hafen/mond"


class Pc:
    """Ein Projekt mit `origin`. Karte 12 ist geprüft, ihr Branch `karte-12-kran` gepusht."""

    def __init__(self, folder: Path, check: str = GREEN) -> None:
        self.yard = Yard(folder / "Hafen")
        self.desk = boards.Desk(folder)
        for _ in range(CARD - 1):
            self.desk.add()
        assert self.desk.in_column(Column.DONE) == CARD
        self.world = FakeWorld()
        self.world.people.answer = ()
        self.office = Office(
            "hafen", "Hafen", str(self.yard.folder), merging=OfficeMerging(check, 1)
        )
        self.world.offices.answer = (self.office,)
        self.git = ProjectGit(
            lambda path: RepositoryFollower(GitProject(path, lambda: BEGIN)),
            offices=lambda: self.world.offices.answer,  # pyright: ignore[reportArgumentType, reportReturnType]
            people=lambda: self.world.people.answer,  # pyright: ignore[reportArgumentType, reportReturnType]
            now=lambda: BEGIN,
        )
        self.git.interval = 0.05
        self.merger: Merger = ProjectMerging(Merging(self.yard.bench))
        self.more: dict[str, Any] = {"checkouts": self.git}
        self.pace = Pace(publish=0.01)

    @contextmanager
    def open(self) -> Generator[Site]:
        sources = replace(
            self.world.sources(),
            git=self.git,
            board=self.desk.board,
            merger=self.merger,
            **self.more,
        )
        self.building = Building(sources, lambda: BEGIN, self.pace)
        with running(self.building) as (client, _, _):
            yield Site(client)

    def commits(self) -> list[str]:
        """Was über das Zusammenführen an der Karte steht."""
        entries = self.desk.detail(CARD).entries
        return [each.text for each in entries if each.what is What.MERGED]

    def worktree(self) -> Path:
        return self.yard.worktree("kran", "karte-12-kran").folder

    def connect(self, answer: Requests | ForgeError, origin: str = f"{PAGE}.git") -> Forge:
        """`origin` ist jetzt ein Projekt im Netz. Zusammengeführt wird dort nichts."""
        self.yard.git("remote", "set-url", "origin", origin)
        service = Forge(answer)
        settings = Settings(self.yard.folder.parent / "einstellungen")
        self.more |= {
            "desks": OfficeDesks(
                Desks(dict.fromkeys(Service, service), PassingKeyring(), lambda: BEGIN),
                self.git.origin,
            ),
            "attachments": OfficeFolders(settings, Folders(), proposing(), lambda: (), None),
        }
        return service

    def confirm(self, server: str = "https://github.com") -> None:
        office = replace(self.office, connection=OfficeConnection(server))
        self.world.offices.answer = (office,)


class Forge:
    def __init__(self, answer: Requests | ForgeError) -> None:
        self.answer = answer
        self.asked = 0

    def look(self, remote: Remote) -> Requests:
        self.asked += 1
        if isinstance(self.answer, ForgeError):
            raise self.answer
        return self.answer


class Scripted(Merger):
    """Tut nur, was der Test will."""

    def __init__(self, act: Callable[..., Merged]) -> None:
        self.act = act
        self.wanted: list[Wanted] = []
        self.resumed: list[str] = []

    def merge(
        self,
        office: Office,
        wanted: Wanted,
        course: Course,
        landed: Callable[[Landing], None],
        free: Callable[[], bool],
    ) -> Merged:
        self.wanted.append(wanted)
        return self.act(course, landed, free)

    def resume(self, office: Office, landed: Callable[[Landing], None]) -> None:
        self.resumed.append(office.id)

    def still_checked(self, office: Office, branch: str, approved: datetime) -> bool | None:
        return None


@pytest.fixture
def pc(own_settings: Path) -> Pc:
    return Pc(own_settings)


def press(site: Site, **body: object) -> tuple[int, str]:
    answer = site.post(PATH, body)
    return answer.status_code, answer.json()["detail"] if answer.content else ""


def until(there: Callable[[], object]) -> None:
    end = time.monotonic() + 20
    while not there():
        assert time.monotonic() < end
        time.sleep(0.01)


def ended(site: Site) -> dict[str, Any]:
    until(lambda: site.get(PATH)["lauf"]["ergebnis"])
    return site.get(PATH)


def lacks(site: Site, words: str) -> None:
    """Sobald das Büro die Änderung gesehen hat."""
    until(lambda: site.get(PATH)["fehlt"] == words)
    assert missing(site) == words


def missing(site: Site) -> str:
    """Was fehlt, steht vor dem Klick da, und der Klick sagt dasselbe."""
    look = site.get(PATH)
    assert press(site) == (409, look["fehlt"])
    assert look["lauf"] is None
    return look["fehlt"]


def test_from_the_click_to_the_commit_at_the_card(pc: Pc) -> None:
    with pc.open() as site:
        look = site.get(PATH)
        assert look == {
            "branch": "karte-12-kran",
            "fehlt": None,
            "seite": None,
            "pruefbefehl": GREEN,
            "commit": None,
            "lauf": None,
        }
        assert press(site) == (204, "")
        look = ended(site)
        assert look["lauf"]["ergebnis"] == "fertig"
        assert look["commit"] == pc.yard.there() == pc.yard.head()
        assert (look["lauf"]["ausgabe"].strip(), look["lauf"]["hauptordner"]) == ("1", None)
        assert list(differences(example(LOOK), look)) == []
        last = site.get(f"karten/{CARD}")["verlauf"][-1]
        assert (last["was"], last["text"]) == ("zusammengefuehrt", look["commit"])
        assert last["wer"]["name"] == "du"
        assert git(pc.yard.origin, "log", "-1", "--format=%s", "main") == "Karte 12: Kran\n"
        # Noch einmal gedrückt geschieht nichts.
        assert press(site) == (409, "Zu Karte 12 gibt es keinen Branch, der noch nicht"
                                    " zusammengeführt ist.")  # fmt: skip
    assert pc.commits() == [look["commit"]]
    assert pc.yard.leftovers() == []


def test_without_a_check_it_asks_first(pc: Pc) -> None:
    pc.world.offices.answer = (replace(pc.office, merging=OfficeMerging()),)
    before = pc.yard.there()
    with pc.open() as site:
        assert site.get(PATH)["pruefbefehl"] is None
        code, why = press(site)
        assert (code, why[:51]) == (428, "Für dieses Büro ist kein Prüfbefehl eingetragen: Ni")
        assert pc.yard.there() == before
        assert press(site, trotzdem=True) == (204, "")
        assert ended(site)["commit"] == pc.yard.there()


def test_a_red_check_is_told_with_its_output(pc: Pc) -> None:
    pc.world.offices.answer = (replace(pc.office, merging=OfficeMerging(RED, 1)),)
    before = pc.yard.there()
    with pc.open() as site:
        press(site)
        look = ended(site)
        assert look["lauf"]["ergebnis"] == "rot"
        assert look["lauf"]["ausgabe"].strip() == "Szene kaputt"
        assert (look["commit"], look["fehlt"]) == (None, None), "ein neuer Versuch geht"
    assert (pc.yard.there(), pc.commits()) == (before, [])


def test_two_clicks_at_once_are_one_merge(pc: Pc) -> None:
    go = Event()

    def wait(course: Any, *_: Any) -> Merged:
        assert go.wait(20)
        raise MergeError(Failure.CONFLICT, sentence("merge.conflict"), ("a.gd",) * (MOST_FILES + 1))

    merger = pc.merger = Scripted(wait)
    with pc.open() as site:
        assert press(site) == (204, "")
        busy = "Hier läuft schon ein Zusammenführen, für Karte 12."
        assert press(site) == (409, busy)
        look = site.get(PATH)["lauf"]
        assert (look["schritt"], look["versuch"], look["ergebnis"]) == ("holt", 1, None)
        go.set()
        look = ended(site)["lauf"]
        assert (look["schritt"], len(look["dateien"]), look["weitere"]) == (None, MOST_FILES, 1)
    [wanted] = merger.wanted
    tip, [approval] = (
        pc.yard.there("karte-12-kran"),
        [each.at for each in pc.desk.detail(CARD).entries if each.what is What.APPROVED],
    )
    assert wanted == Wanted("karte-12-kran", tip, "Karte 12: Kran", "12", GREEN, 60, approval)


def test_it_can_be_cancelled_until_the_push(pc: Pc) -> None:
    slow = f'{PYTHON} -c "import time; time.sleep(60)"'
    pc.world.offices.answer = (replace(pc.office, merging=OfficeMerging(slow, 1)),)
    before = pc.yard.there()
    with pc.open() as site:
        nothing = "Hier läuft gerade nichts, das sich abbrechen ließe."
        answer = site.post(f"{PATH}/abbrechen")
        assert (answer.status_code, answer.json()["detail"]) == (409, nothing)
        press(site)
        until(lambda: site.get(PATH)["lauf"]["schritt"] == "prueft")
        assert site.post(f"{PATH}/abbrechen").status_code == 204
        assert ended(site)["lauf"]["ergebnis"] == "abgebrochen"
        assert site.post(f"{PATH}/abbrechen").status_code == 409
    assert (pc.yard.there(), pc.yard.leftovers()) == (before, [])


def test_during_the_push_it_is_too_late(pc: Pc) -> None:
    go = Event()
    push = pc.yard.bench.push

    def slowly(project: Path, landing: Landing) -> bool:
        assert go.wait(20)
        return push(project, landing)

    pc.yard.bench.push = slowly  # pyright: ignore[reportAttributeAccessIssue]
    with pc.open() as site:
        press(site)
        until(lambda: site.get(PATH)["lauf"]["schritt"] == "pusht")
        answer = site.post(f"{PATH}/abbrechen")
        assert answer.status_code == 409
        assert answer.json()["detail"] == "Zum Abbrechen ist es zu spät: Der Push läuft schon."
        go.set()
        assert ended(site)["commit"] == pc.yard.there()


def test_who_pressed_first_needs_no_clearing_up_after_the_start(pc: Pc) -> None:
    def conflict(*_: object) -> Merged:
        raise MergeError(Failure.CONFLICT, sentence("merge.conflict"))

    merger = pc.merger = Scripted(conflict)
    with pc.open() as site:
        until(lambda: merger.resumed)
        press(site)
        ended(site)
        joining = pc.building.joining
        assert joining
        joining.resume(pc.office)
    assert merger.resumed == ["hafen"]


def test_going_home_cancels_it_and_clears_up(pc: Pc) -> None:
    slow = f'{PYTHON} -c "import time; time.sleep(60)"'
    pc.world.offices.answer = (replace(pc.office, merging=OfficeMerging(slow, 1)),)
    before = pc.yard.there()
    with pc.open() as site:
        press(site)
        until(lambda: site.get(PATH)["lauf"]["schritt"] == "prueft")
    assert (pc.yard.there(), pc.yard.leftovers(), pc.commits()) == (before, [], [])


def test_what_is_missing_stands_there(pc: Pc) -> None:
    yard, folder = pc.yard, pc.worktree()
    with pc.open() as site:
        pc.desk.board.move("hafen", CARD, Column.NEXT, USER, reason="Er kippt")
        assert missing(site) == "Karte 12 ist noch nicht mit „gut“ geprüft."
        for step in (Column.RUNNING, Column.CHECKING, Column.DONE):
            pc.desk.board.move("hafen", CARD, step, USER)
        (folder / "neu.gd").write_text("1", encoding="utf-8")
        lacks(site, "In karte-12-kran ist eine Datei nicht committet.")
        git(folder, "add", "--all")
        yard.git("-C", str(folder), "commit", "--quiet", "-m", "Mehr", minute=3)
        lacks(site, "karte-12-kran ist nicht gepusht, oder bei origin steht etwas anderes.")
        soon = (datetime.now(BEGIN.tzinfo) - BEGIN) / timedelta(minutes=1)
        (folder / "neu.gd").write_text("2", encoding="utf-8")
        git(folder, "add", "--all")
        yard.git("-C", str(folder), "commit", "--quiet", "-m", "Spät", minute=soon)
        yard.git("push", "--quiet", "origin", "karte-12-kran")
        lacks(site, "In karte-12-kran kam nach dem Prüfen noch etwas dazu.")
    assert pc.commits() == []


def test_a_commit_changed_after_the_approval_is_not_approved(pc: Pc) -> None:
    """`--amend` lässt das Datum stehen, an dem er zuerst geschrieben wurde."""
    folder = pc.worktree()
    (folder / "kran.gd").write_text("Ungeprüft", encoding="utf-8")
    git(folder, "add", "--all")
    amend = ("commit", "--amend", "--quiet", "--no-edit")
    pc.yard.git("-C", str(folder), *amend, minute=24 * 60)
    pc.yard.git("push", "--quiet", "--force", "origin", "karte-12-kran")
    before = pc.yard.there()
    with pc.open() as site:
        lacks(site, "In karte-12-kran kam nach dem Prüfen noch etwas dazu.")
    assert pc.yard.there() == before


def test_an_older_commit_that_came_after_the_approval_is_not_approved(pc: Pc) -> None:
    """Am Datum ist er nicht zu erkennen. Git weiß, wann sich der Branch bewegte."""
    pc.yard.branch("andere", ("anders.gd", "1"), start="karte-12-kran")
    pc.yard.git("branch", "-f", "karte-12-kran", "andere", minute=24 * 60)
    pc.yard.git("push", "--quiet", "origin", "karte-12-kran")
    before = pc.yard.there()
    with pc.open() as site:
        lacks(site, "In karte-12-kran kam nach dem Prüfen noch etwas dazu.")
    assert (pc.yard.there(), pc.commits()) == (before, [])


def test_without_an_origin(pc: Pc) -> None:
    pc.yard.git("remote", "remove", "origin")
    with pc.open() as site:
        assert missing(site) == "Das Projekt hat kein origin, zu dem es pushen könnte."


def test_somebody_works_there(pc: Pc) -> None:
    folder = str(pc.worktree())
    pc.world.people.answer = (person("spiel", name="Kräne", folder=folder),)
    with pc.open() as site:
        until(lambda: site.get(PATH)["fehlt"])
        assert missing(site) == "Dort arbeitet gerade Kräne."
        pc.world.people.answer = (
            person("spiel", name="Kräne", folder=folder, condition=Condition.FREE),
        )
        until(lambda: site.get(PATH)["fehlt"] is None)


def test_which_branch_it_is_must_be_clear(pc: Pc) -> None:
    pc.yard.branch("karte-12-anders", ("anders.gd", "1"))
    with pc.open() as site:
        assert missing(site) == (
            "Zu dieser Karte gehören mehrere Branches: karte-12-anders, karte-12-kran."
            " Welcher gilt, weiß das Büro nicht."
        )
        other = site.get("karten/3/zusammenfuehren")
        assert (other["branch"], other["fehlt"], other["commit"]) == (None, None, None)


def test_without_git_there_is_nothing_to_merge(pc: Pc) -> None:
    folder = pc.yard.folder.parent / "Verein"
    folder.mkdir()
    pc.world.offices.answer = (replace(pc.office, folder=str(folder)),)
    with pc.open() as site:
        look = site.get(PATH)
        assert (look["branch"], look["fehlt"]) == (None, None)
        assert press(site)[0] == 409
        assert site.client.get(f"/api/bueros/weg/{PATH}").status_code == 404
        assert site.client.get("/api/bueros/hafen/karten/99/zusammenfuehren").status_code == 404


def test_git_that_cannot_be_read_is_told(pc: Pc) -> None:
    with pc.open() as site:
        until(lambda: site.client.get("/api/stand").json()["bueros"][0]["git"])
        (pc.yard.folder / ".git" / "HEAD").write_text("kaputt", encoding="utf-8")
        until(lambda: site.get(PATH)["fehlt"])
        assert missing(site).startswith("Die Branches sind gerade nicht lesbar: ")


def test_the_main_folder_waits_while_somebody_works_in_it(pc: Pc) -> None:
    pc.world.people.answer = (person("leitung", folder=str(pc.yard.folder)),)
    with pc.open() as site:
        until(lambda: site.client.get("/api/stand").json()["bueros"][0]["git"])
        press(site)
        behind = ended(site)["lauf"]["hauptordner"]
    assert behind == "Dein Hauptordner liegt zurück: Dort arbeitet gerade jemand."


def test_as_long_as_nobody_knows_who_is_there_the_main_folder_waits(pc: Pc) -> None:
    del pc.more["checkouts"]
    pc.worktree()
    with pc.open() as site:
        press(site)
        assert "Dort arbeitet gerade jemand" in ended(site)["lauf"]["hauptordner"]


def test_a_board_that_cannot_write_is_made_up_for(pc: Pc, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> None:
        raise BoardError(sentence("board.locked"))

    monkeypatch.setattr(pc.desk.board, "merged", broken)
    with pc.open() as site:
        press(site)
        look = ended(site)
        assert look["lauf"]["ergebnis"] == "stoerung"
        assert look["lauf"]["satz"].startswith("Der Branch ist zusammengeführt, aber an der Karte")
        commit = pc.yard.there()
        monkeypatch.undo()
        assert press(site) == (204, "")
        until(pc.commits)
        assert pc.commits() == [commit] == [pc.yard.there()]


def test_a_mistake_of_ours_does_not_look_as_if_it_still_ran(pc: Pc) -> None:
    def broken(*_: object) -> Merged:
        raise ZeroDivisionError

    pc.merger = Scripted(broken)
    with pc.open() as site:
        press(site)
        run = ended(site)["lauf"]
        assert (run["ergebnis"], "ZeroDivisionError" in run["satz"]) == ("stoerung", True)


def test_after_a_crash_the_card_hears_of_it_on_the_next_start(pc: Pc) -> None:
    with pytest.raises(Crash):
        pc.yard.merge(GREEN, bench=Dying(pc.yard.bench, "push", after=True))
    gone = replace(pc.office, id="weg", folder="D:\\Weg", found=False)
    pc.world.offices.answer = (gone, pc.office)
    with pc.open():
        until(pc.commits)
    assert pc.commits() == [pc.yard.there()]
    with pc.open() as site:
        assert site.get(PATH)["commit"] == pc.yard.there()
    assert pc.commits() == [pc.yard.there()]


def test_a_board_that_is_broken_at_the_start_stops_nothing(
    pc: Pc, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(Crash):
        pc.yard.merge(GREEN, bench=Dying(pc.yard.bench, "push", after=True))

    def broken(*_: object) -> None:
        raise BoardError(sentence("board.locked"))

    monkeypatch.setattr(pc.desk.board, "merged", broken)
    with pc.open() as site:
        until(lambda: "Zusammenführen nach dem Neustart" in caplog.text)
        assert site.get(PATH)["branch"] == "karte-12-kran"


CRANE = PullRequest(7, "Kran", "karte-12-kran", "hafenmeister", BEGIN, f"{PAGE}/pull/7")


def test_an_open_pull_request_goes_first(pc: Pc) -> None:
    """Den Dienst fragt erst der Klick. Was er sagte, steht danach da."""
    service = pc.connect(Requests((replace(CRANE, foreign=True), CRANE)))
    merger = pc.merger = Scripted(lambda *_: pytest.fail("führt zusammen"))
    with pc.open() as site:
        assert site.get(PATH)["fehlt"] is None, "ohne Verbindung weiß es das nicht"
        assert service.asked == 0
    pc.confirm()
    with pc.open() as site:
        until(lambda: press(site)[0] == 409)
        why = "Für karte-12-kran ist Pull Request 7 offen. Führ ihn dort zusammen."
        assert missing(site) == why
        assert site.get(PATH)["seite"] == f"{PAGE}/pull/7"
    assert merger.wanted == []


def test_a_service_that_is_silent_is_no_yes(pc: Pc) -> None:
    pc.connect(ForgeError(sentence("forge.unreachable", server="github.com")))
    pc.confirm()
    pc.merger = Scripted(lambda *_: pytest.fail("führt zusammen"))
    with pc.open() as site:
        assert site.get(PATH)["fehlt"] is None
        why = "Der Server sagt gerade nicht, ob dafür ein Pull Request offen ist."
        assert press(site) == (409, why)
        assert site.get(PATH)["fehlt"] is None, "der nächste Klick fragt wieder"


def test_only_what_the_service_says_now_counts(pc: Pc) -> None:
    def conflict(*_: object) -> Merged:
        raise MergeError(Failure.CONFLICT, sentence("merge.conflict"))

    service = pc.connect(Requests())
    pc.confirm()
    merger = pc.merger = Scripted(conflict)
    with pc.open() as site:
        assert press(site) == (204, "")
        ended(site)
        service.answer = ForgeError(sentence("forge.unreachable", server="github.com"))
        why = "Der Server sagt gerade nicht, ob dafür ein Pull Request offen ist."
        assert press(site) == (409, why)
        # Einen Augenblick später ist einer offen. Die Antwort von eben zählt nicht.
        service.answer = Requests((CRANE,), 1)
        why = "Für karte-12-kran ist Pull Request 7 offen. Führ ihn dort zusammen."
        assert press(site) == (409, why)
        service.answer = Requests((replace(CRANE, branch="licht"),), 21)
        assert press(site) == (
            409,
            "Beim Server sind 21 Pull Requests offen, das Büro sieht nur 1."
            " Sieh dort nach, ob einer zu karte-12-kran gehört.",
        )
    assert (service.asked, len(merger.wanted)) == (4, 1)


def test_a_protected_branch_opens_the_page_for_a_pull_request(pc: Pc) -> None:
    def protected(*_: object) -> Merged:
        raise MergeError(Failure.PROTECTED, sentence("merge.protected"))

    service = pc.connect(Requests())
    pc.confirm()
    pc.merger = Scripted(protected)
    with pc.open() as site:
        assert press(site) == (204, "")
        assert ended(site)["seite"] == f"{PAGE}/compare/main...karte-12-kran?expand=1"
    assert service.asked == 1, "das Ansehen fragt nur diesen PC"


def test_a_server_nobody_confirmed_is_not_guessed(pc: Pc) -> None:
    def protected(*_: object) -> Merged:
        raise MergeError(Failure.PROTECTED, sentence("merge.protected"))

    pc.connect(Requests(), "git@nas:hafen/mond.git")
    pc.merger = Scripted(protected)
    with pc.open() as site:
        press(site)
        assert ended(site)["seite"] is None


@pytest.fixture
def show(monkeypatch: pytest.MonkeyPatch) -> Generator[Site]:
    """Die Vorführung, in der jeder Schritt kurz ist."""
    monkeypatch.setattr(demo_merging, "A_STEP", 0.05)
    sources, now = demo(standing_at=108)
    with running(Building(sources, now, Pace(publish=0.01))) as (client, _, _):
        yield Site(client, "mondhafen")


def finished(site: Site, path: str) -> dict[str, Any]:
    until(lambda: site.get(path)["lauf"]["ergebnis"])
    return site.get(path)


def test_the_demo_merges_a_checked_card(show: Site) -> None:
    path = "karten/9/zusammenfuehren"
    assert show.post(path, {}).status_code == 204
    look = finished(show, path)
    assert look["lauf"]["ausgabe"]
    assert look["commit"] == show.get("karten/9")["verlauf"][-1]["text"]
    git = show.get("git")
    assert git["commits"][0]["id"] == look["commit"]
    [branch] = [each for each in git["branches"] if each["name"] == "karte-9-container"]
    assert branch["stand"] == "fertig"


def test_the_demo_has_a_conflict_too(show: Site) -> None:
    path = "karten/8/zusammenfuehren"
    show.post(path, {})
    run = finished(show, path)["lauf"]
    assert (run["ergebnis"], len(run["dateien"])) == ("konflikt", 2)


def test_the_demo_can_be_cancelled(show: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo_merging, "A_STEP", 20)
    path = "karten/9/zusammenfuehren"
    show.post(path, {})
    assert show.post(f"{path}/abbrechen").status_code == 204
    assert finished(show, path)["lauf"]["ergebnis"] == "abgebrochen"


def test_the_demo_does_without_a_check_and_knows_its_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(demo_merging, "A_STEP", 0)
    sources, _ = demo(standing_at=108)
    assert sources.merger
    office = next(each for each in sources.offices.read().value if each.id == "mondhafen")
    wanted = Wanted("karte-9-container", None, "Karte 9", "9", None, 60)
    told: list[Landing] = []
    done = sources.merger.merge(office, wanted, Course(), told.append, lambda: True)
    assert (done.output, told) == ("", [done.landing])
    for place, branch in ((office, "weg"), (replace(office, id="neu"), "karte-9-container")):
        with pytest.raises(MergeError) as caught:
            sources.merger.merge(
                place, replace(wanted, branch=branch), Course(), told.append, lambda: True
            )
        assert caught.value.failure is Failure.OBSTACLE
