"""Was eine Sitzung beim Abgeben aus der Hand gibt, gefragt an echten kleinen Repos (ADR 0075)."""

import sys
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from subprocess import CalledProcessError

import pytest

from officorama.board.adapters import session_git
from officorama.board.adapters.folder_file import FolderFiles
from officorama.board.adapters.session_git import SessionGit
from officorama.board.domain.handing_in import UNANSWERED, HandedIn
from officorama.git.domain.reach import Tip
from officorama.shared import git_command
from officorama.shared.git import run_git
from tests.unit.repo import BEGIN, Repo, lose_repository
from tests.unit.test_git_branches import Harbour


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path / "Hafen")


@pytest.fixture
def crane(harbour: Harbour) -> Repo:
    """Der Worktree der Sitzung, auf dem Branch `kran`."""
    return harbour.worktree("kran", "-b", "kran")


def at(minute: float) -> datetime:
    return BEGIN + timedelta(minutes=minute)


def sleepy(*_: object) -> list[str]:
    return [sys.executable, "-c", "import time; time.sleep(9)"]


def commit_of(place: Repo, name: str) -> str:
    return run_git(place.folder, "rev-parse", name, patience=10).decode().strip()


def tip(place: Repo, since: float, *, again: bool = False) -> Tip | None:
    handed = SessionGit(place.folder).handed_in(at(since), again=again)
    assert handed != UNANSWERED
    return handed.tip if handed else None


def test_her_own_commits_since_she_took_the_card(crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    assert tip(crane, 6) is None
    crane.commit("kran.gd", "2", 10)
    crane.commit("kran.gd", "3", 11)
    assert tip(crane, 6) == Tip(crane.head(), "kran")
    assert tip(crane, -10) == Tip(crane.head(), "kran")


def test_what_others_did_is_not_hers(harbour: Harbour, crane: Repo) -> None:
    """Ein Prüfer holt den Branch, ein anderer Worktree committet: Beides ist nicht von ihr."""
    checker = harbour.worktree("pruefen", "--detach")
    crane.commit("kran.gd", "1", 5)
    checker.git("switch", "--quiet", "--detach", "kran", minute=6)
    checker.git("reset", "--quiet", "--hard", "main", minute=7)
    assert tip(checker, 1) is None
    checker.commit("probe.gd", "1", 8)
    assert tip(checker, 1) == Tip(checker.head())


def test_the_newest_main_brings_nothing_of_her_own(harbour: Harbour, crane: Repo) -> None:
    harbour.commit("kai.gd", "Neu\n", 3)
    crane.commit("kran.gd", "1", 1)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=5)
    assert tip(crane, 4) is None
    # Kam die Karte wegen eines Konflikts zurück, ist genau das ihre Arbeit.
    assert tip(crane, 4, again=True) == Tip(crane.head(), "kran")


def test_a_rebase_makes_no_commit_of_her_own(harbour: Harbour, crane: Repo) -> None:
    crane.commit("kran.gd", "1", 1)
    harbour.commit("kai.gd", "Neu\n", 3)
    crane.git("rebase", "--quiet", "main", minute=5)
    assert tip(crane, 4) is None
    assert tip(crane, 4, again=True) == Tip(crane.head(), "kran")


def test_her_commit_stays_hers_after_a_rebase(harbour: Harbour, crane: Repo) -> None:
    """Das Reflog nennt die alte Kennung, und die liegt danach nirgends mehr."""
    crane.commit("kran.gd", "1", 5)
    before = crane.head()
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("rebase", "--quiet", "main", minute=7)
    assert crane.head() != before
    assert tip(crane, 4) == Tip(crane.head(), "kran")
    crane.commit("kran.gd", "2", 8)
    crane.git("switch", "--quiet", "--detach", "main", minute=9)
    assert tip(crane, 4) == Tip(commit_of(harbour, "kran"), "kran")


@pytest.mark.parametrize("address", [str, Path.as_uri])
def test_a_pull_with_rebase_and_then_another_branch(
    harbour: Harbour, crane: Repo, address: Callable[[Path], str]
) -> None:
    """Im Reflog steht der Befehl, und darin die Adresse. Die hat manchmal einen Doppelpunkt."""
    crane.commit("kran.gd", "1", 5)
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("pull", "--quiet", "--rebase", address(harbour.folder), "main", minute=7)
    built = crane.head()
    crane.git("switch", "--quiet", "--detach", "main", minute=8)
    assert tip(crane, 4) == Tip(built, "kran")


def test_what_she_does_elsewhere_afterwards_is_not_the_card(harbour: Harbour, crane: Repo) -> None:
    harbour.branch("licht", ("licht.gd", "1"))
    crane.commit("kran.gd", "1", 5)
    built = crane.head()
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("switch", "--quiet", "licht", minute=7)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=8)
    assert tip(crane, 4) == Tip(built, "kran")


def test_a_conflict_with_main_is_no_commit_of_her_own(harbour: Harbour, crane: Repo) -> None:
    """Git schreibt dann `commit (merge)`, bei einem glatten Merge nicht."""
    crane.commit("kai.gd", "Meins\n", 1)
    harbour.commit("kai.gd", "Deins\n", 3)
    with pytest.raises(CalledProcessError):
        crane.git("merge", "--quiet", "main", minute=5)
    crane.commit("kai.gd", "Beides\n", 6)
    assert tip(crane, 4) is None
    assert tip(crane, 4, again=True) == Tip(crane.head(), "kran")


def test_pushed_and_only_there(harbour: Harbour, crane: Repo) -> None:
    """Der Pull Request ist offen, den Branch hier hat sie schon gelöscht."""
    harbour.with_remote()
    crane.git("remote", "set-head", "origin", "main")
    crane.commit("kran.gd", "1", 5)
    built = crane.head()
    crane.git("push", "--quiet", "origin", "kran")
    crane.git("switch", "--quiet", "--detach", "main", minute=6)
    crane.git("branch", "--quiet", "-D", "kran")
    assert tip(crane, 4) == Tip(built, "kran")


def test_her_work_stays_on_its_branch_when_she_moves_on(crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    built = crane.head()
    crane.git("switch", "--quiet", "--detach", "main", minute=6)
    assert tip(crane, 1) == Tip(built, "kran")
    crane.git("branch", "--quiet", "-D", "kran")
    assert tip(crane, 1) is None


def test_without_a_commit_there_is_nothing(tmp_path: Path) -> None:
    empty = Repo(tmp_path / "leer")
    assert tip(empty, 0) is None
    (tmp_path / "ohne").mkdir()
    assert SessionGit(tmp_path / "ohne").handed_in(at(0), again=False) is None


def test_the_first_folder_with_work_counts(harbour: Harbour, crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    place = SessionGit(harbour.folder, crane.folder)
    assert place.handed_in(at(1), again=False) == HandedIn(Tip(crane.head(), "kran"))


def test_the_shared_main_folder_says_nothing_about_her(harbour: Harbour, crane: Repo) -> None:
    """Dort begann sie, seitdem baut sie im Worktree. Was im Hauptordner geschah, war jemand
    anderes: einmal ein Merge der Leitung, einmal ein Commit des Testers."""
    harbour.branch("licht", ("licht.gd", "1"))
    crane.commit("kran.gd", "1", 5)
    place = SessionGit(crane.folder, harbour.folder)
    harbour.git("merge", "--quiet", "--no-ff", "--no-edit", "licht", minute=7)
    assert place.handed_in(at(6), again=True) is None
    harbour.git("switch", "--quiet", "-c", "test", minute=8)
    harbour.commit("probe.gd", "1", 9)
    assert place.handed_in(at(6), again=False) is None
    # Hat das Büro nichts anderes vermerkt, baut sie dort.
    built = Tip(harbour.head(), "test")
    assert SessionGit(harbour.folder).handed_in(at(6), again=False) == HandedIn(built)


def test_silent_git_says_so(crane: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    def said() -> HandedIn | None:
        return SessionGit(crane.folder).handed_in(at(0), again=False)

    with monkeypatch.context() as patch:
        patch.setattr(git_command, "_COMMAND", ("git-gibt-es-nicht",))
        assert said() == UNANSWERED
    for limit in ("PATIENCE", "TOGETHER"):
        with monkeypatch.context() as patch:
            patch.setattr(session_git, limit, 0.05)
            patch.setattr(session_git, "git_command", sleepy)
            assert said() == UNANSWERED
    lose_repository(crane.folder)
    assert said() == UNANSWERED


def test_where_somebody_builds_is_noted(tmp_path: Path) -> None:
    notes = FolderFiles(tmp_path / "eigenes")
    assert notes.of("p-spiel") is None
    folder = tmp_path / "Süd kran"
    folder.mkdir()
    notes.note("p-spiel", str(folder))
    assert notes.of("p-spiel") == folder
    folder.rmdir()
    assert notes.of("p-spiel") is None
    notes.note("p-spiel", "kran")
    assert notes.of("p-spiel") is None
