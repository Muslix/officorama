"""Die Git-Ansicht über echtes HTTP: mit einem echten kleinen Repo und in der Vorführung."""

import json
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.board_paper import PLACE
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.project_git import ProjectGit
from officorama.buero.adapters.wire_git import MOST_FILES, git_as_json
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.branches import viewed
from officorama.buero.domain.readings import Checkout, Condition, Office, Safety
from officorama.git.adapters.git_project import GitProject
from officorama.git.application.following import RepositoryFollower
from officorama.git.domain.branches import BranchState, Outcome, Overview, Trial
from officorama.git.domain.repository import Branch, Commit, Repository
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.repo import BEGIN
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_git_branches import Harbour
from tests.unit.test_wire import differences, example

LOOK = "/api/bueros/<id>/git?anzahl=200`"
COMMIT = "/api/bueros/<id>/git/commits/<commit>`"
QUICK = Pace(publish=0.01)


@pytest.fixture
def harbour(own_settings: Path) -> Harbour:
    return Harbour(own_settings / "Hafen")


class Pc:
    """Ein PC mit zwei Projekten, eines davon ohne Git."""

    def __init__(self, harbour: Harbour) -> None:
        self.harbour = harbour
        club = harbour.folder.parent / "Verein"
        club.mkdir()
        self.world = FakeWorld()
        self.world.offices.answer = (
            Office("hafen", "Hafen", str(harbour.folder)),
            Office("verein", "Verein", str(club)),
        )
        self.git = ProjectGit(
            lambda path: RepositoryFollower(GitProject(path, lambda: BEGIN)),
            offices=lambda: self.world.offices.answer,  # pyright: ignore[reportArgumentType, reportReturnType]
            people=lambda: self.world.people.answer,  # pyright: ignore[reportArgumentType, reportReturnType]
            now=lambda: BEGIN,
        )

    def building(self) -> Building:
        sources = replace(self.world.sources(), checkouts=self.git, git=self.git)
        return Building(sources, lambda: BEGIN, QUICK)


def test_branches_commits_and_changes_of_a_real_project(harbour: Harbour) -> None:
    harbour.branch("karte-12-kran", ("docs/spiel/A.md", "<b>1</b>\n"))
    harbour.branch("licht", ("licht.gd", "1"))
    harbour.git("merge", "--quiet", "--no-ff", "licht", "-m", "Licht", minute=5)
    crane = harbour.worktree("kran", "karte-12-kran")
    pc = Pc(harbour)
    pc.world.people.answer = (
        person("spiel", name="Kräne", folder=str(crane.folder), condition=Condition.FREE),
    )
    with running(pc.building()) as (client, _, _):
        site = Site(client)
        [here, club] = client.get("/api/stand").json()["bueros"]
        assert (here["git"]["offen"], club["git"]) == (1, None)
        look = site.get("git")
        assert list(differences(example(LOOK), look)) == []
        found = {branch["name"]: branch for branch in look["branches"]}
        assert {name: branch["stand"] for name, branch in found.items()} == {
            "karte-12-kran": "arbeit",
            "licht": "fertig",
        }
        assert (found["karte-12-kran"]["wer"], found["karte-12-kran"]["karte"]) == ("Kräne", 12)
        assert len(site.get("git?anzahl=1")["commits"]) == 1
        written = site.get(f"git/commits/{found['karte-12-kran']['letzter']['id']}")
        assert list(differences(example(COMMIT), written)) == []
        assert written["dateien"] == [
            {"pfad": "docs/spiel/A.md", "dazu": 1, "weg": 0, "bild": False}
        ]
        change = site.get(f"git/commits/{written['id']}/aenderung?datei=docs/spiel/A.md")
        assert change["gekuerzt"] is False
        assert change["text"].endswith("+<b>1</b>\n")


def test_a_picture_comes_as_a_picture_and_nothing_else_does(harbour: Harbour) -> None:
    harbour.commit("art/kran.png", "\0Kran", 1)
    harbour.commit("logo.svg", "<svg><script/></svg>", 2)
    with running(Pc(harbour).building()) as (client, _, _):
        logo, crane, _ = Site(client).get("git")["commits"]
        path = f"/api/bueros/hafen/git/commits/{crane['id']}"
        assert client.get(path).json()["dateien"][0]["bild"] is True
        answer = client.get(f"{path}/bild?datei=art/kran.png")
        assert (answer.content, answer.headers["content-type"]) == (b"\0Kran", "image/png")
        path = f"/api/bueros/hafen/git/commits/{logo['id']}"
        assert client.get(path).json()["dateien"][0]["bild"] is False
        for wrong in ("logo.svg", "art/kran.png", "hafen.gd"):
            answer = client.get(f"{path}/bild?datei={wrong}")
            assert (answer.status_code, answer.json()["detail"][:11]) == (404, "Dieses Bild")


def test_what_does_not_work_says_why(harbour: Harbour) -> None:
    with running(Pc(harbour).building()) as (client, _, _):

        def refused(path: str) -> tuple[int, str]:
            answer = client.get(f"/api/bueros/{path}")
            return answer.status_code, answer.json()["detail"]

        assert refused("gibt-es-nicht/git")[0] == 404
        why = "Die Branches sind gerade nicht lesbar: der Ordner hat kein Git."
        assert refused("verein/git") == (503, why)
        gone = "Diesen Commit gibt es hier nicht mehr."
        for commit in ("0" * 40, "--all", "main"):
            assert refused(f"hafen/git/commits/{commit}") == (404, gone)
        [commit] = Site(client).get("git")["commits"]
        assert refused(f"hafen/git/commits/{commit['id']}/aenderung?datei=weg.gd") == (
            404,
            "Dieser Commit ändert die Datei nicht.",
        )
        for count in ("0", "5001", "viele"):
            assert client.get(f"/api/bueros/hafen/git?anzahl={count}").status_code == 422


def test_the_wall_learns_what_the_view_found(harbour: Harbour) -> None:
    """Nach einem Squash ging `main` an derselben Stelle weiter: Das sieht nur die Ansicht."""
    harbour.branch("kran", ("hafen.gd", "Kran\n"))
    harbour.squash("kran")
    harbour.commit("hafen.gd", "Kran, aber größer\n", 20)
    pc = Pc(harbour)
    building = pc.building()
    with running(building) as (client, _, _):
        site = Site(client)

        def on_the_wall() -> dict[str, Any]:
            return client.get("/api/stand").json()["bueros"][0]["git"]

        before = on_the_wall()
        assert before["offen"] == 1
        assert [branch["stand"] for branch in site.get("git")["branches"]] == ["fertig"]
        wait_until(lambda: on_the_wall()["offen"] == 0)
        after = on_the_wall()
        assert after["aenderung"] != before["aenderung"]
        # Danach weiß die Wand dasselbe, und noch einmal hinsehen ändert nichts mehr.
        site.get("git")
        assert on_the_wall() == after


def wait_until(there: Callable[[], bool]) -> None:
    end = time.monotonic() + 10
    while not there():
        assert time.monotonic() < end
        time.sleep(0.02)


def test_the_copy_of_the_board_is_nobodys_open_work(harbour: Harbour) -> None:
    copy = harbour.folder / PLACE
    harbour.commit("docs/team/ABLAUF.md", "1", 1)
    copy.write_text("Karten")
    pc = Pc(harbour)
    with running(pc.building()) as (client, _, _):
        assert Site(client).get("git")["nicht_committet"] == 1
    pc.world.safety.answer = Safety(copied=frozenset({"hafen"}))
    with running(pc.building()) as (client, _, _):
        assert Site(client).get("git")["nicht_committet"] == 0


def test_a_view_before_the_first_round(harbour: Harbour) -> None:
    pc = Pc(harbour)
    sources = replace(pc.world.sources(), git=pc.git)
    pc.world.checkouts.answer = {}
    with running(Building(sources, lambda: BEGIN, QUICK)) as (client, _, _):
        look = Site(client).get("git")
        assert (look["haupt"]["name"], look["nicht_committet"]) == ("main", 0)


def test_many_conflicts_are_counted() -> None:
    files = tuple(f"{number:02}.gd" for number in range(MOST_FILES + 5))
    state = BranchState(
        Branch("kran", "1"), Commit("1", NOON, "Kran"), trial=Trial(Outcome.CONFLICT, files)
    )
    shown = git_as_json(viewed(Overview(None, (state,)), Checkout(Repository(NOON)), (), ()))[
        "branches"
    ]
    [branch] = json.loads(json.dumps(shown))
    assert branch["zusammenfuehren"]["weitere"] == 5
    assert len(branch["zusammenfuehren"]["dateien"]) == MOST_FILES


def test_the_demo_shows_every_kind_of_branch() -> None:
    with running(Building(*demo(standing_at=108), QUICK)) as (client, _, _):
        site = Site(client, "mondhafen")
        look = site.get("git")
        assert list(differences(example(LOOK), look)) == []
        branches = {branch["name"]: branch for branch in look["branches"]}
        assert {branch["stand"] for branch in branches.values()} == {"arbeit", "wartet", "fertig"}
        assert {branch["uebernommen"] for branch in branches.values()} == {
            None,
            "ganz",
            "inhaltlich",
        }
        trials = {
            branch["zusammenfuehren"]["stand"]
            for branch in branches.values()
            if branch["zusammenfuehren"]
        }
        assert trials == {"glatt", "konflikt", "unverwandt"}
        assert branches["gezeiten"]["worktree"]["fehlt"] is True
        assert (branches["kran"]["vor"], branches["kran"]["hinter"]) == (2, 2)
        assert (branches["moewen"]["vor"], branches["ladezeit"]["vor"]) == (0, 2)
        [here, club] = client.get("/api/stand").json()["bueros"]
        assert here["git"]["offen"] == sum(
            branch["stand"] != "fertig" for branch in branches.values()
        )
        assert club["git"] is None
        assert client.get("/api/bueros/vereinsseite/git").status_code == 503
        pictures: list[str] = []
        # Jeder Vorgänger ist da, und jeder Commit hat etwas zu zeigen.
        known = {commit["id"] for commit in look["commits"]}
        for commit in look["commits"]:
            assert set(commit["eltern"]) <= known
            content = site.get(f"git/commits/{commit['id']}")
            assert list(differences(example(COMMIT), content)) == []
            assert content["dateien"], commit["titel"]
            for file in content["dateien"]:
                change = site.get(f"git/commits/{commit['id']}/aenderung?datei={file['pfad']}")
                assert change["text"].startswith("@@") is (file["dazu"] is not None)
                if file["bild"]:
                    pictures.append(f"git/commits/{commit['id']}/bild?datei={file['pfad']}")
        [picture] = pictures
        answer = client.get(f"/api/bueros/mondhafen/{picture}")
        assert answer.headers["content-type"] == "image/png"
        assert answer.content.startswith(b"\x89PNG")
        assert client.get(f"/api/bueros/mondhafen/{picture}.png").status_code == 404
        title = "Aufgaben für heute verteilt"
        plain = next(commit["id"] for commit in look["commits"] if commit["titel"] == title)
        path = f"/api/bueros/mondhafen/git/commits/{plain}/bild?datei=a.png"
        assert client.get(path).status_code == 404
        assert site.get("git?anzahl=3")["mehr"] is True
        first = look["commits"][0]["id"]
        for path in ("0" * 40, f"{first}/aenderung?datei=weg.gd"):
            assert client.get(f"/api/bueros/mondhafen/git/commits/{path}").status_code == 404


@pytest.mark.parametrize("second", range(0, 180, 20))
def test_the_demo_has_branches_at_any_time(second: int) -> None:
    sources, _ = demo(standing_at=second)
    harbour, _ = sources.offices.read().value
    assert sources.git
    look = sources.git.overview(harbour, 500)
    dates = [each.commit.at for each in look.log]
    assert dates == sorted(dates, reverse=True)
    checkout = sources.checkouts.read().value["mondhafen"]
    assert checkout
    assert [state.branch for state in look.branches] == list(checkout.repository.branches)
