"""Fragt ein echtes kleines Repo mit erfundenen Branches und Zeiten."""

from datetime import timedelta
from pathlib import Path

import pytest

from officorama.verlauf.adapters.git_repository import GitRepository, main_folder
from officorama.verlauf.domain.period import Period
from officorama.verlauf.ports.sources import RepositoryError, SharedFile
from tests.unit.repo import BEGIN, Repo

HOUR = timedelta(hours=1)
FIRST = Period(BEGIN, BEGIN + HOUR)
SECOND = Period(BEGIN + HOUR, BEGIN + 2 * HOUR)


@pytest.fixture
def repo(own_settings: Path) -> Repo:
    repo = Repo(own_settings / "Mein Spiel")
    repo.commit("spiel/welt.gd", "1", -60)
    return repo


def test_a_commit_counts_once_and_when_it_was_written(repo: Repo) -> None:
    repo.git("switch", "--quiet", "-c", "tor")
    repo.commit("tor.gd", "1", 10)
    repo.git("switch", "--quiet", "-c", "licht")
    repo.commit("licht.gd", "1", 20)
    # Um 9:59 geschrieben, um 10:30 in den Branch übernommen: war vorher.
    repo.commit("licht.gd", "2", 30, written=-1)
    repo.git("switch", "--quiet", "main")
    repo.commit("a.gd", "1", 0)
    repo.commit("a.gd", "2", 60)
    repo.git("merge", "--quiet", "--no-ff", "-m", "Tor dazu", "tor", minute=70)
    commits = GitRepository(repo.folder).commits
    # „tor“ ist inzwischen im Hauptbranch, seine Arbeit zählt darum dort.
    assert commits(FIRST) == {"main": 2, "tor": 0, "licht": 1}
    assert commits(SECOND) == {"main": 1, "tor": 0, "licht": 0}
    assert sum(commits(Period(FIRST.begin, SECOND.end)).values()) == 4


def test_files_changed_in_two_open_branches(repo: Repo) -> None:
    for minute, branch in ((10, "tor"), (20, "licht")):
        repo.git("switch", "--quiet", "-c", branch, "main")
        repo.commit("spiel/größe.gd", branch, minute)
        repo.commit(f"{branch}.gd", branch, minute)
    repo.git("branch", "licht-kopie")
    repo.git("switch", "--quiet", "--orphan", "eigen")  # Den gab es vor 10:50 Uhr noch nicht.
    repo.commit("spiel/größe.gd", "eigen", 50)
    repo.git("switch", "--quiet", "main")
    repository = GitRepository(repo.folder)

    def shared(minute: float) -> object:
        return repository.shared_files(BEGIN + timedelta(minutes=minute))

    both = [SharedFile("spiel/größe.gd", ("licht", "tor"))]
    assert shared(-90) == []  # Da gab es noch nichts.
    assert shared(20) == []  # Zwei Namen für denselben Stand sind nicht zwei Änderungen.
    assert shared(21) == both
    repo.git("merge", "--quiet", "--no-ff", "-m", "Tor dazu", "tor", minute=40)
    assert shared(41) == []
    assert shared(40) == both  # Gleicher Zeitraum, gleiche Zahlen.
    # „eigen“ hat mit dem Hauptbranch nichts gemeinsam und wird nie mit ihm zusammengeführt.
    assert shared(51) == []
    repo.git("switch", "--quiet", "-c", "brücke", "licht")
    repo.commit("spiel/größe.gd", "brücke", 55)
    assert shared(56) == [
        SharedFile("licht.gd", ("brücke", "licht")),
        SharedFile("spiel/größe.gd", ("brücke", "licht")),
    ]


def test_a_repository_with_master(repo: Repo) -> None:
    repo.git("branch", "-m", "main", "master")
    assert GitRepository(repo.folder).commits(FIRST) == {"master": 0}
    repo.git("branch", "-m", "master", "stamm")
    with pytest.raises(RepositoryError, match="keinen Branch main oder master"):
        GitRepository(repo.folder).commits(FIRST)


def test_the_project_is_found_from_a_worktree_or_subfolder(repo: Repo, tmp_path: Path) -> None:
    worktree = repo.folder / ".claude" / "worktrees" / "tor"
    repo.git("worktree", "add", "--quiet", str(worktree))
    for folder in (repo.folder, repo.folder / "spiel", worktree):
        assert main_folder(folder).samefile(repo.folder)
    assert main_folder(tmp_path) == tmp_path


def test_what_git_says_when_it_does_not_work(repo: Repo, tmp_path: Path) -> None:
    with pytest.raises(RepositoryError, match="der Ordner hat kein Git"):
        GitRepository(tmp_path).commits(FIRST)
    (repo.folder / ".git" / "refs" / "heads" / "main").write_text("1" * 40, encoding="utf-8")
    with pytest.raises(RepositoryError, match="Git meldet: "):
        GitRepository(repo.folder).commits(FIRST)
