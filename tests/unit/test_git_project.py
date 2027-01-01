"""Fragt ein echtes kleines Repo samt Worktree, wie es die Sitzungen benutzen."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.git.adapters.git_project import GitProject
from officorama.git.application.following import Look, RepositoryFollower
from officorama.git.domain.repository import Commit, Repository, Worktree
from officorama.git.ports.project import UnreadableError
from tests.unit.language import said
from tests.unit.repo import BEGIN, Repo, lose_repository

YESTERDAY = BEGIN - timedelta(days=1)
NOW = BEGIN + timedelta(hours=5)


class Harbour(Repo):
    """Ein Projekt mit Gegenstelle und dem Worktree `kran`."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.commit("hafen.gd", "1", 0)
        self.remote = folder.parent / "gegenstelle.git"
        self.git("init", "--quiet", "--bare", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "--quiet", "--set-upstream", "origin", "main")
        self.crane = self.worktree("kran")
        self.project = GitProject(folder, lambda: NOW)

    def worktree(self, name: str) -> Repo:
        path = self.folder / ".claude" / "worktrees" / name
        self.git("worktree", "add", "--quiet", "-b", name, str(path))
        (self.folder / ".git" / "info" / "exclude").write_text("/.claude/worktrees/\n")
        worktree = object.__new__(Repo)
        worktree.folder = path
        return worktree

    def read(self, since: datetime = YESTERDAY) -> Repository:
        found = self.project.read(since)
        assert found
        return found

    def place(self, name: str) -> Worktree:
        [found] = [row for row in self.read().worktrees if row.name == name]
        return found

    def commits(self) -> list[Commit]:
        return list(self.read().commits)


@pytest.fixture
def harbour(own_settings: Path) -> Harbour:
    return Harbour(own_settings / "Hafen")


def names(commits: list[Commit]) -> list[tuple[str, str | None]]:
    """Titel und Worktree."""
    return [(commit.title, commit.worktree and Path(commit.worktree).name) for commit in commits]


def test_a_clean_project(harbour: Harbour) -> None:
    found = harbour.read()
    assert found.asked == NOW
    main, crane = found.worktrees
    assert (Path(main.folder), Path(crane.folder)) == (harbour.folder, harbour.crane.folder)
    assert (main.main, crane.main) == (True, False)
    assert [(row.changed, row.docs, row.unpushed) for row in found.worktrees] == [(0, (), 0)] * 2
    [commit] = found.commits
    assert (commit.title, commit.at, commit.docs, commit.worktree) == (
        "hafen.gd 0",
        BEGIN,
        (),
        None,
    )


def test_uncommitted_files_count_where_they_lie(harbour: Harbour) -> None:
    (harbour.crane.folder / "hafen.gd").write_text("2")
    (harbour.crane.folder / "neu ü.gd").write_text("1")
    handover = harbour.folder / "docs" / "spiel" / "ÜBERGABE.md"
    handover.parent.mkdir(parents=True)
    handover.write_text("neu")
    harbour.git("add", "--all")
    assert harbour.place("kran").changed == 2
    main = harbour.place("Hafen")
    assert (main.changed, main.docs) == (1, ("spiel/ÜBERGABE.md",))


def test_a_worktree_is_no_uncommitted_file_of_the_main_folder(harbour: Harbour) -> None:
    harbour.worktree("licht")
    (harbour.folder / ".git" / "info" / "exclude").unlink()  # Nicht jedes Projekt ignoriert sie.
    (harbour.crane.folder / "kran.gd").write_text("1")
    assert (harbour.place("Hafen").changed, harbour.place("kran").changed) == (0, 1)
    (harbour.folder / ".claude" / "worktrees" / "notiz.txt").write_text("1")
    assert harbour.place("Hafen").changed == 1


def test_commits_not_pushed_yet_count_once(harbour: Harbour) -> None:
    harbour.crane.commit("kran.gd", "1", 1)
    harbour.crane.commit("kran.gd", "2", 2)
    assert (harbour.place("kran").unpushed, harbour.place("Hafen").unpushed) == (2, 0)
    harbour.git("merge", "--quiet", "kran")
    # Was im Hauptordner liegt, ist dort zu pushen und nicht noch einmal im Worktree.
    assert (harbour.place("kran").unpushed, harbour.place("Hafen").unpushed) == (0, 2)
    harbour.git("push", "--quiet")
    assert (harbour.place("kran").unpushed, harbour.place("Hafen").unpushed) == (0, 0)


def test_a_branch_on_the_remote_under_any_name_is_pushed(harbour: Harbour) -> None:
    harbour.crane.commit("kran.gd", "1", 1)
    harbour.crane.git("push", "--quiet", "origin", "kran:anderer-name")
    assert harbour.place("kran").unpushed == 0


def test_with_a_remote_that_got_nothing_yet_everything_is_to_push(harbour: Harbour) -> None:
    harbour.git("update-ref", "-d", "refs/remotes/origin/main")
    assert harbour.place("Hafen").unpushed == 1


def test_without_a_remote_there_is_nothing_to_push(harbour: Harbour) -> None:
    harbour.crane.commit("kran.gd", "1", 1)
    harbour.git("remote", "remove", "origin")
    assert harbour.place("kran").unpushed == 0


def test_a_commit_knows_the_worktree_it_was_made_in(harbour: Harbour) -> None:
    harbour.crane.commit("kran.gd", "1", 1)
    harbour.crane.commit("docs/spiel/UEBERGABE.md", "1", 2)
    harbour.commit("licht.gd", "1", 3)
    expected = [
        ("licht.gd 3", None),
        ("docs/spiel/UEBERGABE.md 2", "kran"),
        ("kran.gd 1", "kran"),
        ("hafen.gd 0", None),
    ]
    assert names(harbour.commits()) == expected
    assert harbour.commits()[1].docs == ("spiel/UEBERGABE.md",)
    # Auch wenn der Branch danach im Hauptbranch aufgeht; die Zusammenführung zählt nicht mit.
    harbour.git("merge", "--quiet", "--no-ff", "-m", "Kran dazu", "kran", minute=4)
    assert names(harbour.commits()) == expected
    # Und wenn ein anderer Worktree den Stand nur übernimmt.
    light = harbour.worktree("licht")
    light.git("merge", "--quiet", "--ff-only", "main", minute=5)
    assert names(harbour.commits()) == expected


def test_a_rewritten_commit_still_belongs_to_its_worktree(harbour: Harbour) -> None:
    harbour.crane.commit("kran.gd", "1", 1)
    harbour.crane.git("commit", "--quiet", "--amend", "-m", "Kran dreht sich", minute=2)
    assert names(harbour.commits())[0] == ("Kran dreht sich", "kran")
    harbour.commit("licht.gd", "1", 3)
    harbour.crane.git("rebase", "--quiet", "main", minute=4)
    assert dict(names(harbour.commits())) == {
        "Kran dreht sich": "kran",
        "licht.gd 3": None,
        "hafen.gd 0": None,
    }
    harbour.crane.git("cherry-pick", "HEAD~1", "--allow-empty", "--keep-redundant-commits")
    assert names(harbour.commits()).count(("licht.gd 3", "kran")) == 1


def test_only_what_is_new_since_then(harbour: Harbour) -> None:
    harbour.commit("licht.gd", "1", 30)
    since = harbour.read(BEGIN + timedelta(minutes=10))
    assert names(list(since.commits)) == [("licht.gd 30", None)]
    # Der Zeitraum wandert um Mitternacht weiter, auch wenn sich im Repo nichts bewegt.
    assert harbour.read(BEGIN + timedelta(minutes=40)).commits == ()


def test_detached_work_and_a_stash(harbour: Harbour) -> None:
    harbour.crane.git("switch", "--quiet", "--detach")
    harbour.crane.commit("kran.gd", "1", 1)
    assert names(harbour.commits())[0] == ("kran.gd 1", "kran")
    assert harbour.place("kran").unpushed == 1
    (harbour.crane.folder / "kran.gd").write_text("2")
    harbour.crane.git("stash", minute=2)
    assert [commit.title for commit in harbour.commits()] == ["kran.gd 1", "hafen.gd 0"]
    assert harbour.place("kran").changed == 0


def test_a_repository_without_any_commit(own_settings: Path) -> None:
    empty = Repo(own_settings / "Neu")
    (empty.folder / "idee.txt").write_text("1")
    found = GitProject(empty.folder, lambda: NOW).read(YESTERDAY)
    assert found
    [main] = found.worktrees
    assert (main.main, main.changed, main.unpushed, found.commits) == (True, 1, 0, ())


def test_an_office_in_a_subfolder_has_its_own_docs(harbour: Harbour) -> None:
    harbour.commit("spiele/hafen/docs/grafik/UEBERGABE.md", "1", 1)
    harbour.commit("docs/grafik/UEBERGABE.md", "1", 2)
    found = GitProject(harbour.folder / "spiele" / "hafen", lambda: NOW).read(YESTERDAY)
    assert found
    assert [commit.docs for commit in found.commits] == [(), ("grafik/UEBERGABE.md",), ()]


def test_a_deleted_worktree_and_a_bare_repository_have_no_files(harbour: Harbour) -> None:
    harbour.crane.commit("kran.gd", "1", 1)
    harbour.git("worktree", "move", str(harbour.crane.folder), str(harbour.folder.parent / "fort"))
    (harbour.folder.parent / "fort").rename(harbour.folder.parent / "umgezogen")
    assert [row.name for row in harbour.read().worktrees] == ["Hafen"]
    assert names(harbour.commits()) == [("kran.gd 1", None), ("hafen.gd 0", None)]

    bare = harbour.remote
    harbour.git("-C", str(bare), "worktree", "add", "--quiet", str(bare.parent / "arbeit"), "main")
    found = GitProject(bare.parent / "arbeit", lambda: NOW).read(YESTERDAY)
    assert found
    [only] = found.worktrees
    assert (only.name, only.main) == ("arbeit", False)


def test_an_ordinary_folder_has_no_git(own_settings: Path) -> None:
    folder = own_settings / "Verein"
    folder.mkdir()
    assert GitProject(folder, lambda: NOW).read(YESTERDAY) is None


@pytest.mark.parametrize("office", ["", "spiele/hafen"])
def test_a_damaged_repository_is_not_an_ordinary_folder(harbour: Harbour, office: str) -> None:
    folder = harbour.folder / office
    folder.mkdir(parents=True, exist_ok=True)
    (harbour.folder / ".git" / "HEAD").write_bytes(b"\0" * 21)  # so nach einem Stromausfall
    with pytest.raises(UnreadableError, match="Git erkennt das Repo nicht"):
        GitProject(folder, lambda: NOW).read(YESTERDAY)


def test_whoever_is_in_trouble_keeps_what_was_known(harbour: Harbour) -> None:
    follower = RepositoryFollower(harbour.project)
    known = follower.look(YESTERDAY)
    assert known == Look(known=True, repository=harbour.read())
    lose_repository(harbour.crane.folder)
    with pytest.raises(UnreadableError, match="Git meldet: "):
        harbour.read()
    now = follower.look(YESTERDAY)
    assert (now.known, now.repository) == (True, known.repository)
    assert now.trouble
    assert said(now.trouble).startswith("Git meldet: ")


def test_a_broken_repository_was_never_known(harbour: Harbour) -> None:
    (harbour.folder / ".git" / "config").write_text("[kaputt\n")
    look = RepositoryFollower(harbour.project).look(YESTERDAY)
    assert (look.known, look.repository) == (False, None)
    assert look.trouble


def test_nothing_is_written_and_a_foreign_lock_does_not_matter(harbour: Harbour) -> None:
    (harbour.folder / "hafen.gd").touch()
    for lock in ("index.lock", "HEAD.lock", "packed-refs.lock", "worktrees/kran/index.lock"):
        (harbour.folder / ".git" / lock).touch()

    def files() -> dict[Path, tuple[int, bytes]]:
        found = [path for path in harbour.folder.rglob("*") if path.is_file()]
        return {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in found}

    before = files()
    harbour.read()
    assert files() == before
