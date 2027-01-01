"""Was ein Branch vom Hauptbranch verpasst hat, gefragt an echten kleinen Repos (ADR 0066)."""

from pathlib import Path
from typing import Any

import pytest

from officorama.git.adapters import git_drift
from officorama.git.adapters.git_project import GitProject
from officorama.git.application.following import RepositoryFollower
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.drift import Arrival, Drift, Lag
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError
from tests.unit.repo import BEGIN, Repo
from tests.unit.test_git_branches import TEXT, Harbour


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path / "Hafen")


def drift(harbour: Harbour, *branches: str) -> Drift:
    found = harbour.follower.drift(branches)
    assert found
    return found


def news(harbour: Harbour, branch: str, since: str | None) -> list[tuple[str, tuple[str, ...]]]:
    newest = drift(harbour).main.commit
    found = harbour.follower.arrivals(branch, since, newest)
    return [(each.title, each.files) for each in found]


def test_how_far_behind_and_where_it_collides(harbour: Harbour) -> None:
    harbour.branch("glatt", ("licht.gd", "1"))
    harbour.branch("quer", ("kai.gd", "Meins\n"), ("hafen.gd", "Meins\n"))
    before = harbour.head()
    assert drift(harbour, "glatt", "quer", "weg").lags == {"glatt": Lag(), "quer": Lag()}
    harbour.commit("kai.gd", "Deins\n", 5)
    harbour.commit("nebel.gd", "1", 6)
    found = drift(harbour, "glatt", "quer")
    assert (found.main.name, found.main.commit) == ("main", harbour.head())
    assert found.lags == {"glatt": Lag(2), "quer": Lag(2, ("kai.gd",))}
    assert not harbour.follower.holds("glatt", harbour.head())
    assert harbour.follower.holds("glatt", before)
    assert not harbour.follower.holds("weg", before)


def test_what_has_nothing_in_common_collides_nowhere(harbour: Harbour) -> None:
    harbour.git("switch", "--quiet", "--orphan", "seite")
    harbour.commit("index.html", "1", 1)
    harbour.git("switch", "--quiet", "main")
    start = harbour.head()
    harbour.commit("index.html", "2", 2)
    assert drift(harbour, "seite").lags == {"seite": Lag(2, unrelated=True)}
    assert harbour.states()["seite"].lag == Lag(2, unrelated=True)
    assert news(harbour, "seite", start) == []


def test_the_newest_state_may_only_be_known_from_the_remote(harbour: Harbour) -> None:
    """Das Büro schiebt zuerst nach `origin`; das lokale `main` holt der Nutzer vielleicht nie."""
    harbour.branch("kran", ("kai.gd", "Meins\n"))
    harbour.with_remote()
    start = harbour.head()
    assert drift(harbour, "kran").main.name == "main"
    harbour.commit("kai.gd", "Deins\n", 5)
    there = harbour.head()
    harbour.git("push", "--quiet", "origin", "main")
    harbour.git("reset", "--quiet", "--hard", start)
    found = drift(harbour, "kran")
    assert (found.main.name, found.main.commit) == ("origin/main", there)
    assert found.lags["kran"] == Lag(1, ("kai.gd",))
    # Hat der lokale etwas Eigenes, ist er nicht bloß alt.
    harbour.commit("nebel.gd", "1", 6)
    assert drift(harbour, "kran").main.name == "main"


def test_only_what_changes_the_same_files_is_news(harbour: Harbour) -> None:
    harbour.branch("karte-7-licht", ("kai.gd", "Licht\n"), ("licht.gd", "1"))
    harbour.branch("karte-8-nebel", ("nebel.gd", "1"))
    start = harbour.head()
    harbour.git("switch", "--quiet", "-c", "karte-9", "main")
    harbour.commit("kai.gd", "Kai\n", 3)
    harbour.git("switch", "--quiet", "main")
    harbour.git("merge", "--quiet", "--no-ff", "karte-9", "-m", "Karte 9: Kai", minute=5)
    merge = harbour.head()
    harbour.commit("hafen.gd", "1", 6)
    assert harbour.follower.arrivals("karte-7-licht", start, harbour.head()) == (
        Arrival(merge, "Karte 9: Kai", ("kai.gd",)),
    )
    # Vor einem Neustart ging vielleicht mehr hinein, als sich das Büro merkte.
    assert news(harbour, "karte-7-licht", None) == [("Karte 9: Kai", ("kai.gd",))]
    assert news(harbour, "karte-8-nebel", start) == []
    assert news(harbour, "karte-7-licht", harbour.head()) == []
    assert news(harbour, "weg", start) == []


def test_a_squash_is_news_for_others_and_not_for_its_own_branch(harbour: Harbour) -> None:
    harbour.branch("kran", ("kai.gd", "Kran\n"), ("kai.gd", "Kran 2\n"))
    harbour.branch("licht", ("kai.gd", "Licht\n"))
    start = harbour.head()
    harbour.squash("kran")
    assert news(harbour, "licht", start) == [("kran zusammengefasst", ("kai.gd",))]
    assert news(harbour, "kran", start) == []
    # Auch nicht, wenn dort danach jemand weiterbaut: Alles von ihm ist angekommen.
    harbour.commit("kai.gd", "Kran 3\n", 12)
    assert news(harbour, "kran", start) == []


def test_what_is_open_in_the_worktree_counts_too(harbour: Harbour) -> None:
    crane: Repo = harbour.worktree("kran", "-b", "kran")
    start = harbour.head()
    harbour.commit("kai.gd", "Deins\n", 5)
    assert news(harbour, "kran", start) == []
    (crane.folder / "kai.gd").write_text(TEXT + "Meins\n", encoding="utf-8", newline="\n")
    assert news(harbour, "kran", start) == [("kai.gd 5", ("kai.gd",))]


def test_a_file_git_does_not_know_yet_counts_too(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kommt eine gleichen Namens an, ließe sich der Hauptbranch dort nicht hereinholen."""
    crane: Repo = harbour.worktree("kran", "-b", "kran")
    start = harbour.head()
    harbour.commit(".gitignore", "*.tmp\n", 4)
    harbour.commit("spiel/kiste.gd", "Deins\n", 5)
    assert news(harbour, "kran", start) == []
    (crane.folder / "spiel").mkdir()
    (crane.folder / "spiel" / "kiste.gd").write_text("Meins\n", encoding="utf-8")
    assert news(harbour, "kran", start) == [("spiel/kiste.gd 5", ("spiel/kiste.gd",))]

    def slow(folder: Path, *arguments: str, **options: Any) -> bytes:
        if arguments[0] == "ls-files":
            raise GitError("Git antwortet nach 10 Sekunden nicht")
        return run_git(folder, *arguments, **options)

    monkeypatch.setattr(git_drift, "run_git", slow)
    assert news(harbour, "kran", start) == []


def test_the_view_knows_the_newest_state_too(harbour: Harbour) -> None:
    """„Dahinter“ gilt gegen den lokalen Hauptbranch, das Aufholen gegen den neuesten."""
    harbour.branch("kran", ("kai.gd", "Meins\n"))
    harbour.branch("licht", ("licht.gd", "1"))
    harbour.branch("steg", ("steg.gd", "1"))
    harbour.with_remote()
    start = harbour.head()
    harbour.commit("kai.gd", "Deins\n", 5)
    here = harbour.states()
    assert here["kran"].lag == Lag(1, ("kai.gd",))
    harbour.squash("steg")
    harbour.git("push", "--quiet", "origin", "main")
    harbour.git("reset", "--quiet", "--hard", start)
    there = harbour.states()
    assert {name: state.behind for name, state in there.items()} == dict.fromkeys(there, 0)
    assert {name: state.lag for name, state in there.items()} == {
        "kran": Lag(2, ("kai.gd",)),
        "licht": Lag(2),
        "steg": Lag(2, taken=True),
    }
    harbour.git("branch", "--quiet", "neu", "origin/main")
    assert harbour.states()["neu"].lag == Lag()


def test_files_are_named_from_the_project(tmp_path: Path) -> None:
    harbour = Harbour(tmp_path / "Hafen")
    harbour.branch("kran", ("spiel/kran.gd", "1"), ("wurzel.gd", "1"))
    start = harbour.head()
    harbour.commit("spiel/kran.gd", "2", 5)
    harbour.commit("wurzel.gd", "2", 6)
    inner = Harbour.__new__(Harbour)
    inner.folder = harbour.folder / "spiel"
    inner.follower = RepositoryFollower(GitProject(inner.folder, lambda: BEGIN))
    assert news(inner, "kran", start) == [("spiel/kran.gd 5", ("kran.gd",))]
    assert drift(inner, "kran").lags["kran"].conflicts == ("kran.gd",)


def test_without_a_main_branch_or_an_answer(harbour: Harbour) -> None:
    harbour.branch("kran", ("kai.gd", "1"))
    with pytest.raises(RepositoryError):
        harbour.follower.arrivals("kran", "0" * 39 + "1", harbour.head())
    harbour.git("branch", "-m", "main", "stamm")
    assert harbour.follower.drift(["kran"]) is None
