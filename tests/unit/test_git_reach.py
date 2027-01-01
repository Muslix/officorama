"""Ob ein abgegebener Commit im Hauptbranch ist, gefragt an echten kleinen Repos (ADR 0075)."""

from pathlib import Path
from typing import Any

import pytest

from officorama.git.adapters import git_branches
from officorama.git.adapters.git_project import GitProject
from officorama.git.application.following import RepositoryFollower
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError
from tests.unit.repo import BEGIN
from tests.unit.test_git_branches import Harbour, changed


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path / "Hafen")


def tip_of(harbour: Harbour, branch: str) -> Tip:
    commit = run_git(harbour.folder, "rev-parse", branch, patience=10).decode().strip()
    return Tip(commit, branch)


def where(harbour: Harbour, tip: Tip) -> Whereabouts:
    [(asked, found)] = harbour.follower.reached([tip]).items()
    assert asked == tip
    return found


def reach(harbour: Harbour, tip: Tip) -> Reach:
    return where(harbour, tip).reach


def test_two_cards_on_one_branch_and_only_one_is_merged(harbour: Harbour) -> None:
    harbour.branch("spiel", ("kran.gd", "1"))
    first = tip_of(harbour, "spiel")
    harbour.git("switch", "--quiet", "spiel")
    harbour.commit("licht.gd", "1", 2)
    harbour.git("switch", "--quiet", "main")
    second = tip_of(harbour, "spiel")
    assert harbour.follower.reached([first, second]) == {
        first: Whereabouts(),
        second: Whereabouts(),
    }
    harbour.git("merge", "--quiet", "--no-ff", first.commit, "-m", "Kran", minute=5)
    assert (reach(harbour, first), reach(harbour, second)) == (Reach.THERE, Reach.WAITING)


def test_a_squash_counts_even_when_the_branch_is_gone(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"), ("kran.gd", "2"))
    tip = tip_of(harbour, "kran")
    harbour.squash("kran")
    assert reach(harbour, tip) is Reach.THERE
    harbour.git("branch", "--quiet", "-D", "kran")
    assert reach(harbour, tip) is Reach.THERE


def test_what_followed_on_the_branch_arrives_together_with_it(harbour: Harbour) -> None:
    """Nach dem Abgeben kam eine Korrektur dazu, dann führte jemand alles per Squash zusammen."""
    harbour.branch("kran", ("hafen.gd", changed(5, "Kran")))
    tip = tip_of(harbour, "kran")
    harbour.git("switch", "--quiet", "kran")
    harbour.commit("hafen.gd", changed(5, "Kran, richtig"), 3)
    harbour.git("switch", "--quiet", "main")
    harbour.squash("kran")
    assert reach(harbour, tip) is Reach.THERE


def test_a_conflict_names_its_files(harbour: Harbour) -> None:
    harbour.branch("kran", ("kai.gd", "Meins\n"), ("kran.gd", "1"))
    harbour.commit("kai.gd", "Deins\n", 5)
    assert where(harbour, tip_of(harbour, "kran")) == Whereabouts(Reach.CLASHING, ("kai.gd",))


def test_the_files_are_named_from_the_folder_of_the_project(harbour: Harbour) -> None:
    harbour.commit("spiel/kai.gd", "0\n", 1)
    harbour.branch("kran", ("spiel/kai.gd", "Meins\n"))
    harbour.commit("spiel/kai.gd", "Deins\n", 5)
    inner = RepositoryFollower(GitProject(harbour.folder / "spiel", lambda: BEGIN))
    tip = tip_of(harbour, "kran")
    assert inner.reached([tip])[tip].files == ("kai.gd",)


def test_what_nobody_merges_any_more(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    tip = tip_of(harbour, "kran")
    harbour.git("branch", "--quiet", "-D", "kran")
    assert reach(harbour, tip) is Reach.NEVER
    # Liegt sie noch unter einem anderen Namen, kommt sie noch.
    harbour.git("branch", "--quiet", "neuer-name", tip.commit)
    assert reach(harbour, tip) is Reach.WAITING
    assert reach(harbour, Tip("0" * 40, "nie-dagewesen")) is Reach.NEVER


def test_a_rewritten_branch_still_carries_the_work(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    tip = tip_of(harbour, "kran")
    harbour.commit("licht.gd", "1", 3)
    harbour.git("switch", "--quiet", "kran")
    harbour.git("rebase", "--quiet", "main", minute=4)
    harbour.git("switch", "--quiet", "main")
    assert tip_of(harbour, "kran") != tip
    assert reach(harbour, tip) is Reach.WAITING
    # Selbst wenn Git den alten Commit schon weggeräumt hat.
    assert reach(harbour, Tip("0" * 40, "kran")) is Reach.WAITING
    harbour.git("merge", "--quiet", "--no-ff", "kran", "-m", "Kran", minute=5)
    assert reach(harbour, Tip("0" * 40, "kran")) is Reach.THERE


def test_work_without_a_branch_counts_as_long_as_it_lies_somewhere(harbour: Harbour) -> None:
    place = harbour.worktree("probe", "--detach")
    place.commit("probe.gd", "1", 2)
    tip = Tip(place.head())
    assert reach(harbour, tip) is Reach.WAITING
    place.git("switch", "--quiet", "--detach", "main")
    assert reach(harbour, tip) is Reach.NEVER


def test_a_pull_request_arrives_at_the_remote_first(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    tip = tip_of(harbour, "kran")
    harbour.with_remote()
    start = harbour.head()
    harbour.git("merge", "--quiet", "--no-ff", "kran", "-m", "Kran", minute=5)
    harbour.git("push", "--quiet", "origin", "main")
    harbour.git("reset", "--quiet", "--hard", start)
    assert reach(harbour, tip) is Reach.THERE


def test_merged_by_hand_and_not_pushed_counts_too(harbour: Harbour) -> None:
    """`origin` ist inzwischen woanders weiter, das lokale `main` hat die Karte."""
    harbour.branch("kran", ("kran.gd", "1"))
    tip = tip_of(harbour, "kran")
    harbour.with_remote()
    start = harbour.head()
    harbour.commit("licht.gd", "1", 4)
    harbour.git("push", "--quiet", "origin", "main")
    harbour.git("reset", "--quiet", "--hard", start)
    harbour.git("merge", "--quiet", "--no-ff", "kran", "-m", "Kran", minute=5)
    assert reach(harbour, tip) is Reach.THERE


def test_what_has_nothing_in_common_never_arrives(harbour: Harbour) -> None:
    harbour.git("switch", "--quiet", "--orphan", "seite")
    harbour.commit("index.html", "1", 1)
    harbour.git("switch", "--quiet", "main")
    assert reach(harbour, tip_of(harbour, "seite")) is Reach.NEVER


def test_without_a_main_branch_nobody_waits(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    tip = tip_of(harbour, "kran")
    harbour.git("switch", "--quiet", "kran")
    harbour.git("branch", "--quiet", "-D", "main")
    assert reach(harbour, tip) is Reach.NEVER


def test_silent_git_knows_nothing(harbour: Harbour, monkeypatch: pytest.MonkeyPatch) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    harbour.commit("licht.gd", "1", 3)
    tip = tip_of(harbour, "kran")

    def silent(*_: object, **__: Any) -> bytes:
        raise GitError("still")  # pyright: ignore[reportArgumentType]

    with monkeypatch.context() as patch:
        patch.setattr(git_branches, "tried_merge", silent)
        assert reach(harbour, tip) is Reach.UNKNOWN
    with monkeypatch.context() as patch:
        patch.setattr(git_branches.Branches, "_newest", silent)
        assert reach(harbour, tip) is Reach.UNKNOWN
    (harbour.folder / ".git" / "config").write_text("[kaputt\n")
    with pytest.raises(RepositoryError):
        harbour.follower.reached([tip])
