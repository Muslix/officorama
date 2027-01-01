"""Pull Requests in einem Büro, vom Einschalten bis zu „Für dich“: über echtes HTTP, mit echtem Git
und echter Einstellungsdatei. Nur der Dienst im Netz ist nachgestellt."""

import json
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Event, Thread
from typing import Any

import httpx2
import pytest

from officorama.__main__ import open_desks
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_desks import OfficeDesks
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import AlertsFile, Settings
from officorama.buero.adapters.project_git import ProjectGit
from officorama.buero.adapters.watched_alerts import WatchedAlerts
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.lookout import Lookout
from officorama.buero.domain.alarms import broken_main
from officorama.buero.domain.branches import sitting_at
from officorama.buero.domain.connection import Contact, OfficeConnection, broken_in, heard
from officorama.buero.domain.readings import Addressee, Checkout, Usage
from officorama.git.adapters.git_project import GitProject
from officorama.git.application.desks import Desks
from officorama.git.application.following import RepositoryFollower
from officorama.git.application.passing_keyring import PassingKeyring
from officorama.git.domain.refusals import ForgeError, KeyringError, LoginError
from officorama.git.domain.remote import Remote, Service, remote_of
from officorama.git.domain.repository import Branch, Repository, Worktree
from officorama.git.domain.requests import (
    Approval,
    Broken,
    Checks,
    CheckState,
    Desk,
    PullRequest,
    Run,
    Seen,
)
from officorama.shared.language import sentence
from tests.unit.forge import NOON, TOKEN
from tests.unit.language import said
from tests.unit.offices import FakeWorld, person
from tests.unit.proposing import proposing
from tests.unit.repo import Repo
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_wire import differences, example

LOOK = "/api/bueros/<id>/pull-requests`"
QUICK = Pace(publish=0.01)
NAS = "https://nas:3000"
CRANE = PullRequest(7, "Kran", "kran", "hafenmeister", NOON, "x", conflict=False)
RED = Checks(CheckState.RED, ("Tests", "Bau", "Stil", "Netz"))


def run(commit: str, checks: Checks = RED) -> Run:
    return Run(commit * 10, f"Commit {commit}", NOON, f"{NAS}/{commit}", checks)


class LockedKeyring(PassingKeyring):
    """Macht nicht mehr mit, sobald `locked`."""

    def __init__(self) -> None:
        super().__init__()
        self.locked = False

    def _check(self) -> None:
        if self.locked:
            raise KeyringError(sentence("forge.keyring", code="5"))

    def read(self, server: str) -> str | None:
        self._check()
        return super().read(server)

    def keep(self, server: str, token: str) -> None:
        self._check()
        super().keep(server, token)

    def forget(self, server: str) -> None:
        self._check()
        super().forget(server)


class Pc:
    """Zwei Büros, deren Projekte auf demselben Server liegen."""

    def __init__(self, folder: Path) -> None:
        self.own = folder / "eigenes"
        self.settings, folders = Settings(self.own), Folders()
        self.repos: dict[str, Repo] = {}
        proposed = proposing()
        self.attachments = OfficeFolders(self.settings, folders, proposed, lambda: (), None)
        for name in ("Mond", "Sonne"):
            repo = Repo(folder / name)
            (repo.folder / "a.txt").write_text("1")
            repo.git("add", ".")
            repo.git("commit", "--quiet", "-m", "Anfang")
            repo.git("remote", "add", "origin", f"{NAS}/hafen/{name.lower()}.git")
            self.repos[self.attachments.open(str(repo.folder))] = repo
        self.moon, self.sun = self.repos
        self.time = NOON
        self.answer: Desk | ForgeError = Desk()
        self.asked: list[str] = []
        self.keyring = LockedKeyring()
        self.world = FakeWorld()
        self.world.people.answer = ()
        self.offices = AttachedOffices(self.settings, folders, proposed)
        self.offices.interval = 60  # Von selbst sieht hier niemand nach.
        self.git = ProjectGit(
            lambda path: RepositoryFollower(GitProject(path, self.now)),
            offices=lambda: self.offices.read().value,
            people=lambda: (),
            now=self.now,
        )
        self.desks = OfficeDesks(
            Desks(dict.fromkeys(Service, self), self.keyring, self.now), self.git.origin
        )

    def now(self) -> Any:
        return self.time

    def look(self, remote: Remote) -> Desk:
        if remote.service is Service.FORGEJO and self.keyring.read(remote.server) is None:
            why = sentence("forge.token_missing", server=remote.host)
            raise LoginError(why, asked=False)
        self.asked.append(remote.page)
        if isinstance(self.answer, ForgeError):
            raise self.answer
        return self.answer

    @contextmanager
    def open(self) -> Generator[tuple[httpx2.Client, Site, Site]]:
        sources = replace(
            self.world.sources(),
            offices=self.offices,
            attachments=self.attachments,
            checkouts=self.git,
            git=self.git,
            desks=self.desks,
        )
        with running(Building(sources, self.now, QUICK)) as (client, _, _):
            yield client, Site(client, self.moon), Site(client, self.sun)

    @property
    def kept(self) -> dict[str, Any]:
        """Was in der Datei steht, je Büro."""
        rows = json.loads((self.own / "einstellungen.json").read_text("utf-8"))["bueros"]
        return {Path(row["ordner"]).name: row.get("verbindung") for row in rows}


@pytest.fixture
def pc(own_settings: Path) -> Pc:
    return Pc(own_settings)


def connect(site: Site, address: str | None = NAS) -> tuple[int, str]:
    answer = site.post("verbindung", {"adresse": address})
    return answer.status_code, answer.json()["detail"] if answer.content else ""


def sign_in(site: Site, token: object = TOKEN) -> tuple[int, str]:
    answer = site.post("verbindung/token", {"token": token})
    return answer.status_code, answer.json()["detail"] if answer.content else ""


def until(there: Callable[[], bool]) -> None:
    end = time.monotonic() + 8
    while not there():
        assert time.monotonic() < end
        time.sleep(0.01)


def test_nothing_goes_out_before_he_agrees(pc: Pc) -> None:
    with pc.open() as (client, moon, _):
        look = moon.get("pull-requests")
        [shown, _] = client.get("/api/stand").json()["bueros"]
    assert look["dienst"] == {
        "art": "forgejo",
        "server": NAS,
        "projekt": "hafen/mond",
        "fest": True,
        "verschluesselt": True,
        "seite": f"{NAS}/hafen/mond",
    }
    assert (look["verbunden"], look["stand"], shown["git"]["verbunden"]) == (False, None, False)
    assert pc.asked == []


def test_from_switching_on_to_switching_off(pc: Pc) -> None:
    pc.answer = Desk((CRANE,), 1, ever=True, branch="main", runs=(run("a"),), may_merge=True)
    with pc.open() as (client, moon, sun):

        def connected() -> bool:
            return client.get("/api/stand").json()["bueros"][0]["git"]["verbunden"]

        assert connect(moon) == (204, "")
        until(connected)
        look = moon.get("pull-requests")
        assert (look["verbunden"], look["token"], look["anmelden"]) == (True, False, True)
        assert look["problem"] == "Für nas fehlt noch ein Token."
        assert sign_in(moon, f" {TOKEN}\n") == (204, "")
        look = moon.get("pull-requests")
        assert list(differences(example(LOOK), look | {"problem": "", "bisher": ""})) == []
        assert (look["token"], look["anmelden"], look["problem"]) == (True, False, None)
        assert look["stand"]["pull_requests"][0]["wartet_auf_dich"] is True
        assert look["stand"]["laeufe"][0]["pruefungen"]["rot"] == list(RED.failed)
        assert pc.asked == [f"{NAS}/hafen/mond"], "nur dieses Büro, und nur einmal"
        assert sun.get("pull-requests")["verbunden"] is False
        assert pc.kept == {"Mond": {"server": NAS}, "Sonne": None}
        everything = json.dumps(look) + client.get("/api/stand").text + client.get("/").text
        assert TOKEN not in everything
        assert connect(moon, None) == (204, "")
        until(lambda: not connected())
        assert moon.get("pull-requests")["verbunden"] is False
    assert pc.kept == {"Mond": None, "Sonne": None}
    assert pc.keyring.read(NAS) is None
    for file in pc.own.rglob("*"):
        assert file.is_dir() or TOKEN.encode() not in file.read_bytes(), file


def test_the_token_stays_while_another_office_needs_it(pc: Pc) -> None:
    with pc.open() as (_, moon, sun):
        connect(moon)
        connect(sun)
        sign_in(moon)
        assert sun.get("pull-requests")["token"] is True, "ein Server, ein Token"
        # Beide gleich hintereinander: Das zweite darf nicht mit dem alten Stand rechnen.
        assert connect(moon, None) == (204, "")
        assert pc.keyring.read(NAS) == TOKEN
        assert connect(sun, None) == (204, "")
        assert pc.keyring.read(NAS) is None
        # Noch einmal trennen ändert nichts.
        assert connect(sun, None) == (204, "")


def test_only_the_server_from_origin(pc: Pc) -> None:
    with pc.open() as (_, moon, sun):
        for other in ("https://boese.example", "https://nas", ""):
            code, why = connect(moon, other)
            assert (code, why) == (
                409,
                f"Verbunden wird nur mit der Adresse aus origin, also {NAS}.",
            )
        pc.repos[pc.sun].git("remote", "set-url", "origin", "git@nas:hafen/sonne.git")
        assert sun.get("pull-requests")["dienst"]["fest"] is False
        code, why = connect(sun, "http://boese.example")
        assert (code, why[:60]) == (
            409,
            "Verbunden wird nur mit dem Rechner aus origin, also nas. Sch",
        )
        assert connect(sun, "http://nas:3000") == (204, "")
        assert sun.get("pull-requests")["dienst"]["verschluesselt"] is False
    assert pc.kept == {"Mond": None, "Sonne": {"server": "http://nas:3000"}}


def test_when_origin_moves_nothing_goes_out_until_he_agrees_again(pc: Pc) -> None:
    with pc.open() as (_, moon, _):
        connect(moon)
        sign_in(moon)
        moon.get("pull-requests")
        assert len(pc.asked) == 1
        pc.repos[pc.moon].git("remote", "set-url", "origin", "https://boese.example/hafen/mond")
        pc.time += timedelta(minutes=5)
        look = moon.get("pull-requests")
        assert (look["verbunden"], look["bisher"], look["stand"]) == (False, NAS, None)
        assert look["dienst"]["server"] == "https://boese.example"
        assert sign_in(moon) == (409, "Dieses Büro ist gerade mit keinem Forgejo verbunden.")
        assert len(pc.asked) == 1


@pytest.mark.parametrize("origin", ["https://boese.example/hafen/mond", None])
def test_when_origin_moves_for_you_forgets_what_the_old_server_said(
    pc: Pc, origin: str | None
) -> None:
    pc.answer = Desk((CRANE,), 1, ever=True, branch="main", runs=(run("a"),), may_merge=True)
    with pc.open() as (client, moon, _):

        def told() -> list[str]:
            return [each["art"] for each in client.get("/api/stand").json()["fuer_dich"]]

        connect(moon)
        sign_in(moon)
        moon.get("pull-requests")
        until(lambda: told() == ["pull_requests"])
        [contact_] = pc.desks.latest().values()
        assert contact_.seen.broken
        repo = pc.repos[pc.moon]
        if origin:
            repo.git("remote", "set-url", "origin", origin)
        else:
            repo.git("remote", "remove", "origin")
        look = moon.get("pull-requests")
        assert (look["verbunden"], look["bisher"]) == (False, NAS)
        assert (look["dienst"] is None) is (origin is None)
        assert pc.desks.latest() == {}, "daraus entsteht auch die Warnung zum Hauptbranch"
        until(lambda: told() == [])
        # Trennen geht auch dann, und das Token ist weg.
        assert connect(moon, None) == (204, "")
        assert moon.get("pull-requests")["bisher"] is None
    assert pc.keyring.read(NAS) is None
    assert pc.kept["Mond"] is None


def test_a_project_without_a_server(pc: Pc) -> None:
    repo = pc.repos[pc.moon]
    repo.git("remote", "set-url", "origin", "../woanders")
    with pc.open() as (client, moon, _):
        assert moon.get("pull-requests")["dienst"] is None
        repo.git("remote", "rename", "origin", "anders")
        assert moon.get("pull-requests")["dienst"] is None
        assert connect(moon)[0] == 409
        assert sign_in(moon)[0] == 409
        (repo.folder / ".git").rename(repo.folder / "weg")
        answer = client.get(f"/api/bueros/{pc.moon}/pull-requests")
        assert answer.status_code == 503
        assert "nicht lesbar" in answer.json()["detail"]
        assert client.get("/api/bueros/gibt-es-nicht/pull-requests").status_code == 404


def test_github_needs_no_token_here(pc: Pc) -> None:
    pc.repos[pc.moon].git("remote", "set-url", "origin", "git@github.com:hafen/mond.git")
    with pc.open() as (_, moon, _):
        assert connect(moon, "https://github.com") == (204, "")
        look = moon.get("pull-requests")
        assert (look["dienst"]["art"], look["token"], look["problem"]) == ("github", False, None)
        assert look["stand"]["je"] is False
        assert sign_in(moon)[0] == 409


@pytest.mark.parametrize("token", ["", "zwei Worte", "mit\r\nZeile", 5, [TOKEN], {"a": TOKEN}])
def test_what_is_no_token_is_refused_without_repeating_it(pc: Pc, token: object) -> None:
    with pc.open() as (_, moon, _):
        connect(moon)
        code, why = sign_in(moon, token)
    assert (code, why[:30]) == (409, "Das sieht nicht wie ein Token ")


def test_a_keyring_that_does_not_open(pc: Pc) -> None:
    with pc.open() as (_, moon, _):
        connect(moon)
        sign_in(moon)
        moon.get("pull-requests")
        pc.keyring.locked = True
        assert moon.get("pull-requests")["token"] is False
        assert sign_in(moon) == (
            503,
            "Die Windows-Anmeldeinformationsverwaltung macht nicht mit (Fehler 5).",
        )
        # Das Trennen gilt trotzdem.
        assert connect(moon, None)[0] == 503
        assert pc.kept["Mond"] is None
        assert moon.get("pull-requests")["verbunden"] is False


def test_what_cannot_be_saved_does_not_count(pc: Pc) -> None:
    with pc.open() as (_, moon, _):
        (pc.own / "einstellungen.json").write_text("kaputt", "utf-8")
        assert connect(moon)[0] == 503


def test_without_a_network_everything_else_goes_on(pc: Pc) -> None:
    pc.answer = Desk((CRANE,), 1, ever=True)
    with pc.open() as (client, moon, _):
        connect(moon)
        sign_in(moon)
        moon.get("pull-requests")
        pc.answer = ForgeError(sentence("forge.unreachable", server="nas"))
        pc.time += timedelta(minutes=3)
        look = moon.get("pull-requests")
        assert look["problem"] == "nas ist gerade nicht zu erreichen. Alles andere geht weiter."
        assert look["gelesen"] == NOON.isoformat()
        assert look["stand"]["offen"] == 1
        assert moon.get("git")["haupt"]["name"] == "main"
        assert client.get("/api/stand").json()["bueros"][0]["git"]["offen"] == 0


def test_a_server_that_never_answers_does_not_hold_up_closing(pc: Pc) -> None:
    asked, go_on = Event(), Event()

    def silent(remote: Remote) -> Desk:
        asked.set()
        assert go_on.wait(30)
        return Desk()

    pc.look = silent
    try:
        with pc.open() as (client, moon, _):
            connect(moon)
            sign_in(moon)
            path = f"/api/bueros/{pc.moon}/pull-requests"

            def ask() -> None:
                with suppress(httpx2.HTTPError):
                    client.get(path)

            asking = Thread(target=ask)
            asking.start()
            assert asked.wait(5)
            begun = time.monotonic()
        assert time.monotonic() - begun < 5
        asking.join(5)
    finally:
        go_on.set()


def test_for_you_until_he_switches_it_off(pc: Pc) -> None:
    second = replace(CRANE, number=9, title="Kai", created=NOON + timedelta(hours=1))
    pc.answer = Desk((CRANE,), 1, ever=True, may_merge=True)
    with pc.open() as (client, moon, _):

        def notices() -> list[dict[str, Any]]:
            found = client.get("/api/stand").json()["fuer_dich"]
            return [each for each in found if each["art"] == "pull_requests"]

        connect(moon)
        sign_in(moon)
        assert notices() == []
        moon.get("pull-requests")
        until(lambda: bool(notices()))
        [one] = notices()
        assert (one["buero"], one["person"], one["text"]) == (
            pc.moon,
            None,
            "#7 Kran wartet auf dich",
        )
        pc.answer = Desk((second, CRANE), 2, ever=True, may_merge=True)
        pc.time += timedelta(minutes=2)
        moon.get("pull-requests")
        until(lambda: notices() != [one])
        [two] = notices()
        assert two["text"] == "2 Pull Requests warten auf dich"
        assert two["id"] != one["id"]
        assert "#9 Kai" in json.dumps(two, ensure_ascii=False)

        pc.answer = Desk(ever=True, may_merge=True)
        pc.time += timedelta(minutes=2)
        moon.get("pull-requests")
        until(lambda: notices() == [])


def _moon() -> Remote:
    remote = remote_of(f"{NAS}/hafen/mond")
    assert remote
    return remote


MOON = _moon()


def contact(broken: Broken | None) -> dict[str, Contact]:
    return {"hafen": Contact(MOON, Seen(Desk(branch="main"), NOON, broken=broken))}


def test_it_tells_only_of_offices_that_still_are_connected_and_want_it() -> None:
    contacts = contact(Broken(run("a"), run("b")))
    here = OfficeConnection(NAS)
    assert heard({"hafen": here}, contacts) == contacts
    assert heard({}, contacts) == {}
    assert heard({"hafen": OfficeConnection()}, contacts) == {}
    assert heard({"hafen": replace(here, tells=False)}, contacts) == {}
    assert heard({"hafen": OfficeConnection("https://anders")}, contacts) == {}
    assert list(broken_in({"hafen": Contact(MOON, Seen())})) == []
    assert list(broken_in(contact(None))) == []


def test_a_red_main_is_one_warning_until_it_is_green() -> None:
    [first] = broken_main(contact(Broken(run("a"), run("a"))), NOON)
    [later] = broken_main(contact(Broken(run("a"), run("b"))), NOON)
    assert first.id == later.id
    assert (first.office, first.person, first.addressee) == ("hafen", None, Addressee.LEAD)
    assert said(first.text) == "main ist rot (Tests, Bau, Stil, Netz), seit „Commit a“."
    assert later.suggestion
    assert f"bbbbbbb: {NAS}/b" in said(later.suggestion)
    many = run("a", Checks(CheckState.RED, tuple(map(str, range(12)))))
    [long] = broken_main(contact(Broken(many, many)), NOON)
    assert "(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, …)" in said(long.text)
    plain = run("c", Checks(CheckState.RED))
    [other] = broken_main(contact(Broken(plain, plain)), NOON - timedelta(hours=1))
    assert said(other.text) == "main ist rot, seit „Commit c“."
    assert other.id != first.id
    assert other.since == NOON - timedelta(hours=1), "nie in der Zukunft"


def test_the_warning_comes_goes_and_can_be_dismissed(tmp_path: Path) -> None:
    contacts = contact(Broken(run("a"), run("a")))
    world, time_ = FakeWorld(), [NOON]
    office = replace(world.offices.read().value[0], connection=OfficeConnection(NAS))
    lookout = Lookout(AlertsFile(tmp_path), lambda: time_[0])
    watched = WatchedAlerts(
        lookout,
        tuple,
        lambda: Usage(),
        lambda: None,
        lambda: (office,),
        dict,
        lambda: None,
        contacts=lambda: contacts,
    )
    [alert] = watched.read().value
    lookout.acknowledge(alert.id)
    contacts = contact(Broken(run("a"), run("b")))
    time_[0] += timedelta(hours=1)
    assert watched.read().value == (), "der nächste rote Commit ist nichts Neues"
    contacts = contact(Broken(run("c"), run("c")))
    assert [each.id != alert.id for each in watched.read().value] == [True]


def test_who_here_sits_at_the_branch() -> None:
    there = Worktree("D:\\Hafen\\kran")
    checkout = Checkout(
        Repository(NOON, branches=(Branch("kran", "1", there.folder),), worktrees=(there,))
    )
    one, two = (person(each, folder="D:\\Hafen\\kran") for each in ("p1", "p2"))
    assert sitting_at("kran", checkout, [one]) == one
    assert sitting_at("kran", checkout, [one, two]) is None
    assert sitting_at("kran", checkout, []) is None
    assert sitting_at("weg", checkout, [one]) is None


def test_the_demo_shows_every_kind_of_pull_request() -> None:
    with running(Building(*demo(standing_at=108), QUICK)) as (client, _, _):
        offices = [each["id"] for each in client.get("/api/stand").json()["bueros"]]
        without = [Site(client, each).get("pull-requests")["dienst"] is None for each in offices]
        assert sorted(without) == [False, *[True] * (len(offices) - 1)]
        site = Site(client, offices[without.index(False)])
        address = site.get("pull-requests")["dienst"]["server"]
        assert connect(site, address) == (204, "")
        assert site.get("pull-requests")["anmelden"] is True
        assert sign_in(site, "erfunden") == (204, "")
        look = site.get("pull-requests")
        assert list(differences(example(LOOK), look | {"problem": "", "bisher": ""})) == []
        rows = look["stand"]["pull_requests"]
        assert {each["pruefungen"]["stand"] for each in rows} == {*map(str, CheckState), None}
        assert {each["freigabe"] for each in rows} == {*map(str, Approval), None}
        assert {each["konflikt"] for each in rows} == {True, False}
        assert any(each["person"] for each in rows)
        assert any(each["wartet_auf_dich"] for each in rows)
        # Aus einer Kopie des Projekts ist es ein anderer Branch.
        assert [each["person"] for each in rows if each["branch"] == "polnisch"] == [None]


def test_the_real_program_asks_nobody_without_a_token(pc: Pc) -> None:
    desks = open_desks(pc.git)
    [moon, _] = pc.offices.read().value
    remote = desks.remote(moon)
    assert remote == MOON
    assert desks.look(moon.id, MOON).signed_out
    assert desks.latest()[moon.id].seen.signed_out
