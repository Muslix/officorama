"""Die Quelle „Git“ für mehrere Büros, mit echten Repos."""

from datetime import timedelta
from pathlib import Path

import pytest

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import Handed
from officorama.buero.adapters.project_git import ProjectGit
from officorama.buero.domain.closing import closing
from officorama.buero.domain.commits import credited
from officorama.buero.domain.readings import Condition, Office, Offices, People, Person, Usage
from officorama.git.adapters.git_project import GitProject
from officorama.git.application.following import RepositoryFollower
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.reach import Reach, Tip
from officorama.team.domain.team import Role, Team
from tests.unit.language import german, said
from tests.unit.offices import person
from tests.unit.repo import BEGIN, Repo, lose_repository


class Town:
    """Ein Büro mit Git und dem Worktree `kran`, eines ohne und eines, dessen Laufwerk fehlt."""

    def __init__(self, folder: Path) -> None:
        self.harbour = Repo(folder / "Hafen")
        self.harbour.commit("hafen.gd", "1", 0)
        self.crane = folder / "kran"
        self.harbour.git("worktree", "add", "--quiet", "-b", "kran", str(self.crane))
        (folder / "Verein").mkdir()
        self.offices: Offices = (
            Office("hafen", "Hafen", str(folder / "Hafen")),
            Office("verein", "Verein", str(folder / "Verein")),
            Office("weg", "Weg", str(folder / "Weg"), found=False),
        )
        self.people: People = (self.somebody("spiel", self.crane),)
        self.now = BEGIN + timedelta(hours=1)
        self.handed: list[Handed] = []
        self.source = ProjectGit(
            lambda path: RepositoryFollower(GitProject(path, lambda: self.now)),
            offices=lambda: self.offices,
            people=lambda: self.people,
            now=lambda: self.now,
        )

    def somebody(self, name: str, folder: Path) -> Person:
        return person(name, folder=str(folder), condition=Condition.FREE, since=BEGIN)

    def commit_in_crane(self, path: str, minute: float) -> None:
        file = self.crane / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(str(minute))
        self.harbour.git("-C", str(self.crane), "add", "--all")
        self.harbour.git("-C", str(self.crane), "commit", "--quiet", "-m", path, minute=minute)

    def hands_over(self, minute: float) -> None:
        by = Actor("spiel", "Sitzung spiel", "spiel")
        self.handed.append(Handed(by, BEGIN + timedelta(minutes=minute)))

    def owners(self) -> dict[str, str | None]:
        checkout = self.source.read().value["hafen"]
        assert checkout
        return {
            credit.commit.title: credit.person and credit.person.id
            for credit in credited(checkout, self.people, ())
        }

    def reasons(self) -> list[str]:
        offices = self.offices[:2]
        teams = {"hafen": Team(roles=(Role("spiel", "spiel"),))}
        git, handed = self.source.read().value, {"hafen": tuple(self.handed)}
        found = closing(offices, self.people, Usage(), teams, git, handed=handed)
        return [german(row.reason) for row in found.obstacles]


@pytest.fixture
def town(own_settings: Path) -> Town:
    return Town(own_settings)


def test_every_office_has_its_own_git_or_none(town: Town) -> None:
    reading = town.source.read()
    assert (reading.hint, reading.events) == (None, ())
    assert reading.value.keys() == {"hafen", "verein"}
    assert reading.value["verein"] is None
    assert town.source.interval == 30


def test_the_warnings_see_what_was_read_last(town: Town) -> None:
    assert town.source.latest() == {}
    read = town.source.read().value
    assert town.source.latest() == read


def test_a_commit_stays_with_its_maker_when_somebody_else_moves_in(town: Town) -> None:
    town.commit_in_crane("kran.gd", 1)
    assert town.owners() == {"hafen.gd 0": None, "kran.gd": "spiel"}
    town.people = (
        town.somebody("spiel", town.harbour.folder),
        town.somebody("grafik", town.crane),
        person("fremd", "verein", folder=str(town.crane)),
    )
    town.commit_in_crane("licht.gd", 2)
    assert town.owners() == {"hafen.gd 0": None, "kran.gd": "spiel", "licht.gd": "grafik"}


def test_nobody_there_is_not_remembered(town: Town) -> None:
    people, town.people = town.people, ()
    town.commit_in_crane("kran.gd", 1)
    assert town.owners() == {"hafen.gd 0": None, "kran.gd": None}
    town.people = people
    assert town.owners() == {"hafen.gd 0": None, "kran.gd": "spiel"}


def test_yesterday_still_counts_for_the_handover_but_nothing_before(town: Town) -> None:
    town.now = BEGIN + timedelta(days=1, hours=13)
    assert town.owners() == {"hafen.gd 0": None}
    town.now = BEGIN + timedelta(days=2)
    assert town.owners() == {}


def test_from_unsaved_work_to_a_green_light(town: Town) -> None:
    assert town.reasons() == []
    (town.crane / "kran.gd").write_text("1")
    unsaved = "Sitzung spiel hat im Worktree kran eine Änderung noch nicht committet."
    assert town.reasons() == [unsaved]
    town.people = (person("spiel", role="Spiel", folder=str(town.crane), condition=Condition.FREE,
                          since=BEGIN),)  # fmt: skip
    town.commit_in_crane("kran.gd", 1)
    late = "Sitzung spiel hat seit dem letzten Commit keine Übergabe geschrieben."
    assert town.reasons() == [late]
    town.hands_over(2)
    assert town.reasons() == []
    town.commit_in_crane("kran.gd", 3)
    assert town.reasons() == [late]


def test_trouble_in_one_office_is_named_and_the_others_go_on(town: Town) -> None:
    known = town.source.read().value["hafen"]
    lose_repository(town.crane)
    reading = town.source.read()
    assert said(reading.hint).startswith("Git meldet: ")
    assert said(reading.hint).endswith(" (Hafen)")
    assert reading.value == {"hafen": known, "verein": None}


def test_an_office_never_read_is_missing(town: Town) -> None:
    (town.harbour.folder / ".git" / "config").write_text("[kaputt\n")
    reading = town.source.read()
    assert reading.value == {"verein": None}
    assert reading.hint


def test_the_newest_main_branch_comes_from_the_folder_of_the_office(town: Town) -> None:
    town.commit_in_crane("kran.gd", 1)
    since = town.harbour.head()
    town.harbour.commit("kran.gd", "Neu", 2)
    here, club = town.offices[:2]
    drift = town.source.drift(here, ["kran"])
    assert drift
    assert drift.lags["kran"].behind == 1
    newest = drift.main.commit
    [news] = town.source.arrivals(here, "kran", since, newest)
    assert (news.commit, news.files) == (newest, ("kran.gd",))
    assert town.source.holds(here, "kran", since)
    assert not town.source.holds(here, "kran", newest)
    tips = (Tip(since, "kran"), Tip(newest, "main"))
    reached = town.source.reached(here, tips)
    assert [reached[tip].reach for tip in tips] == [Reach.THERE, Reach.THERE]
    with pytest.raises(RepositoryError):
        town.source.drift(club, ["kran"])
