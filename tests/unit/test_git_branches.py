"""Die Git-Ansicht, gefragt an echten kleinen Repos (docs/spec.md, 3.4)."""

import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.git.adapters import git_branches, git_overlaps
from officorama.git.adapters.git_project import GitProject
from officorama.git.application.following import RepositoryFollower
from officorama.git.domain.branches import (
    BranchState,
    ChangedFile,
    Outcome,
    Overview,
    RepositoryError,
    Trial,
    UnknownCommitError,
)
from officorama.git.domain.repository import Taken
from officorama.shared.git_command import GitError
from tests.unit.language import said
from tests.unit.repo import BEGIN, Repo
from tests.unit.test_git_overlaps import everything, write

TEXT = "".join(f"Zeile {number}\n" for number in range(40))


class Harbour(Repo):
    """Zwei Dateien auf `main`, ohne Gegenstelle."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        write(self, "hafen.gd", TEXT)
        self.commit("kai.gd", TEXT, 0)
        (folder / ".git" / "info" / "exclude").write_text("/.claude/worktrees/\n")
        self.follower = RepositoryFollower(GitProject(folder, lambda: BEGIN))

    def branch(self, name: str, *changes: tuple[str, str], start: str = "main") -> None:
        """Ein Branch mit je Änderung einem Commit; danach ist wieder `main` da."""
        self.git("switch", "--quiet", "-c", name, start)
        for minute, (path, data) in enumerate(changes, 1):
            self.commit(path, data, minute)
        self.git("switch", "--quiet", "main")

    def worktree(self, name: str, *options: str) -> Repo:
        path = self.folder / ".claude" / "worktrees" / name
        self.git("worktree", "add", "--quiet", str(path), *options)
        worktree = object.__new__(Repo)
        worktree.folder = path
        return worktree

    def squash(self, name: str, minute: float = 10) -> None:
        self.git("merge", "--squash", name)
        self.git("commit", "--quiet", "-m", f"{name} zusammengefasst", minute=minute)

    def with_remote(self) -> None:
        remote = self.folder.parent / "gegenstelle.git"
        self.git("init", "--quiet", "--bare", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "--quiet", "origin", "main")

    def look(self, count: int = 50) -> Overview:
        return self.follower.overview(count)

    def states(self) -> dict[str | None, BranchState]:
        return {state.branch.name: state for state in self.look().branches}

    def taken(self) -> dict[str | None, Taken | None]:
        """Wie in der Ansicht und wie in jeder Runde: Beide müssen dasselbe sagen."""
        view = {name: state.branch.taken for name, state in self.states().items()}
        repository = self.follower.look(BEGIN - timedelta(days=1)).repository
        assert repository
        assert {branch.name: branch.taken for branch in repository.branches} == view
        return view


@pytest.fixture
def harbour(own_settings: Path) -> Harbour:
    return Harbour(own_settings / "Hafen")


def changed(line: int, words: str) -> str:
    return TEXT.replace(f"Zeile {line}\n", f"{words}\n")


def test_what_is_wholly_in_main(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"), ("kran.gd", "2"))
    harbour.branch("licht", ("licht.gd", "1"), ("licht.gd", "2"))
    harbour.branch("offen", ("boje.gd", "1"))
    harbour.git("merge", "--quiet", "--no-ff", "kran", "-m", "Kran", minute=5)
    harbour.squash("licht")
    assert harbour.taken() == {"kran": Taken.MERGED, "licht": Taken.BY_CONTENT, "offen": None}
    states = harbour.states()
    assert (states["kran"].ahead, states["kran"].behind) == (0, 2)
    assert (states["licht"].ahead, states["licht"].behind) == (2, 4)
    assert [states[name].trial for name in ("kran", "licht")] == [None, None]
    assert states["offen"].trial == Trial(Outcome.CLEAN)
    assert states["offen"].last.title == "boje.gd 1"


def test_a_squash_counts_even_if_main_went_on_there(harbour: Harbour) -> None:
    """Dann stößt der fertige Branch mit `main` zusammen, obwohl alles schon drin ist."""
    harbour.branch("kran", ("hafen.gd", changed(5, "Kran")), ("bild.png", "\0eins"))
    harbour.branch("anders", ("hafen.gd", changed(5, "Anders")), ("bild.png", "\0zwei"))
    harbour.squash("kran")
    harbour.commit("hafen.gd", changed(5, "Kran, aber größer"), 20)
    assert harbour.taken() == {"kran": Taken.BY_CONTENT, "anders": None}
    assert harbour.states()["anders"].trial == Trial(Outcome.CONFLICT, ("bild.png", "hafen.gd"))


def test_a_squash_taken_back_is_open_again(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    harbour.squash("kran")
    harbour.git("revert", "--no-edit", "HEAD", minute=11)
    assert harbour.taken() == {"kran": None}
    assert harbour.states()["kran"].trial == Trial(Outcome.CLEAN)


def test_a_squash_taken_back_stays_open_whatever_main_did_there_later(harbour: Harbour) -> None:
    """Die Arbeit fehlt dann in `main`, obwohl sie dort einmal genauso stand."""
    harbour.branch("kran", ("hafen.gd", changed(5, "Kran")), ("kran.gd", "1"))
    harbour.squash("kran")
    harbour.commit("hafen.gd", TEXT, 11)
    harbour.commit("hafen.gd", changed(5, "Ganz anders"), 12)
    assert harbour.taken() == {"kran": None}
    assert harbour.states()["kran"].trial == Trial(Outcome.CONFLICT, ("hafen.gd",))
    # Kommt sie noch einmal an, zählt das Neueste.
    harbour.commit("hafen.gd", changed(5, "Kran"), 13)
    harbour.commit("hafen.gd", changed(5, "Kran, aber größer"), 15)
    assert harbour.taken() == {"kran": Taken.BY_CONTENT}


def test_a_squash_taken_back_after_other_changes_in_the_file(harbour: Harbour) -> None:
    """So stand die Datei noch nie da. Dass etwas zurückkam, sagt nur der Titel des Commits."""
    harbour.branch("kran", ("hafen.gd", changed(5, "Kran")))
    harbour.squash("kran")
    harbour.commit("hafen.gd", changed(5, "Kran").replace("Zeile 35", "Boje"), 11)
    harbour.git("revert", "--no-edit", "HEAD~1", minute=12)
    harbour.commit("hafen.gd", changed(5, "Ganz anders").replace("Zeile 35", "Boje"), 13)
    assert harbour.taken() == {"kran": None}
    assert harbour.states()["kran"].trial == Trial(Outcome.CONFLICT, ("hafen.gd",))


def test_a_conflict_names_the_files(harbour: Harbour) -> None:
    harbour.branch("kran", ("hafen.gd", changed(5, "Kran")), ("kran.gd", "1"))
    harbour.commit("hafen.gd", changed(5, "Licht"), 5)
    assert harbour.states()["kran"].trial == Trial(Outcome.CONFLICT, ("hafen.gd",))
    # Weit genug auseinander geht es glatt.
    harbour.branch("boje", ("hafen.gd", changed(5, "Licht").replace("Zeile 35", "Boje")))
    assert harbour.states()["boje"].trial == Trial(Outcome.CLEAN)


def test_a_branch_without_a_common_beginning(harbour: Harbour) -> None:
    harbour.git("switch", "--quiet", "--orphan", "gh-pages")
    harbour.commit("index.html", "1", 1)
    harbour.git("switch", "--quiet", "main")
    assert harbour.taken() == {"gh-pages": None}
    assert harbour.states()["gh-pages"].trial == Trial(Outcome.UNRELATED)


def test_worktrees_also_deleted_ones_and_without_a_branch(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    harbour.branch("licht", ("licht.gd", "1"))
    crane, light = harbour.worktree("kran", "kran"), harbour.worktree("licht", "licht")
    loose = harbour.worktree("probe", "--detach")
    ahead = harbour.worktree("versuch", "--detach")
    ahead.commit("versuch.gd", "1", 3)
    shutil.rmtree(light.folder)
    found = {
        (state.branch.name, Path(state.branch.worktree or "").name): state.branch
        for state in harbour.look().branches
    }
    assert set(found) == {("kran", "kran"), ("licht", "licht"), (None, "probe"), (None, "versuch")}
    assert Path(found["kran", "kran"].worktree or "") == crane.folder
    assert [branch.lost for branch in found.values()] == [False, True, False, False]
    assert found[None, "probe"].taken is Taken.MERGED
    assert found[None, "versuch"].taken is None
    repository = harbour.follower.look(BEGIN).repository
    assert repository
    assert repository.branches == tuple(found.values())
    assert loose.folder in [Path(place.folder) for place in repository.worktrees]
    # Auch im Verlauf steht, was in keinem Branch ist.
    assert "versuch.gd 3" in [each.commit.title for each in harbour.look().log]


def test_the_main_folder_may_have_no_branch(harbour: Harbour) -> None:
    harbour.git("switch", "--quiet", "--detach")
    [state] = harbour.look().branches
    assert (state.branch.name, state.branch.taken) == (None, Taken.MERGED)
    main = harbour.look().main
    assert main
    assert main.branch.worktree is None


def test_without_a_remote_nothing_is_missing_there(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    look = harbour.look()
    assert look.main
    for state in (look.main, *look.branches):
        assert (state.unpushed, state.behind_remote) == (None, None)


def test_what_is_not_pushed_and_what_is_missing_from_there(harbour: Harbour) -> None:
    harbour.with_remote()
    harbour.branch("kran", ("kran.gd", "1"), ("kran.gd", "2"))
    harbour.branch("licht", ("licht.gd", "1"))
    harbour.git("push", "--quiet", "origin", "kran", "licht:anderer/name")
    harbour.git("branch", "--quiet", "--force", "kran", "kran~1")
    harbour.git("branch", "--quiet", "boje", "main")
    harbour.commit("neu.gd", "1", 9)
    states = harbour.states()
    main = harbour.look().main
    assert main
    numbers = {
        state.branch.name: (state.unpushed, state.behind_remote)
        for state in (main, *states.values())
    }
    # `licht` liegt dort unter anderem Namen: gesichert, aber ohne Gegenstück.
    assert numbers == {"main": (1, 0), "kran": (0, 1), "licht": (0, None), "boje": (0, None)}


def test_the_same_branch_at_another_remote(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    harbour.git("remote", "add", "forgejo", "gibt-es-nicht")
    harbour.git("update-ref", "refs/remotes/forgejo/kran", "main")
    state = harbour.states()["kran"]
    assert (state.unpushed, state.behind_remote) == (1, 0)


def test_without_main_there_is_nothing_to_compare(harbour: Harbour) -> None:
    harbour.git("branch", "--move", "main", "entwicklung")
    look = harbour.look()
    assert look.main is None
    [state] = look.branches
    assert (state.branch.taken, state.ahead, state.behind, state.trial) == (None,) * 4
    assert harbour.taken() == {"entwicklung": None}
    harbour.git("switch", "--quiet", "--detach")
    assert harbour.taken() == {"entwicklung": None, None: None}


def test_a_project_without_a_commit(own_settings: Path) -> None:
    folder = own_settings / "Neu"
    Repo(folder)
    assert GitProject(folder, lambda: BEGIN).overview(10) == Overview(None)


def test_the_log_with_its_lines(harbour: Harbour) -> None:
    harbour.branch("kran", ("docs/spiel/UEBERGABE.md", "1"))
    harbour.git("merge", "--quiet", "--no-ff", "kran", "-m", "Kran da\n\nMehr Text", minute=5)
    log = harbour.look().log
    assert [each.commit.title for each in log] == [
        "Kran da",
        "docs/spiel/UEBERGABE.md 1",
        "kai.gd 0",
    ]
    ids = [each.commit.id for each in log]
    assert [each.parents for each in log] == [(ids[2], ids[1]), (ids[2],), ()]
    assert [each.commit.docs for each in log] == [(), ("spiel/UEBERGABE.md",), ()]


def test_two_thousand_commits(harbour: Harbour) -> None:
    lines = [
        f"commit refs/heads/main\ncommitter T <t@example.org> {1_800_000_000 + number} +0100\n"
        f"data 4\n{number:04}\n"
        + ("from refs/heads/main^0\n" if number == 0 else "")
        + f"M 100644 inline zahl.txt\ndata 4\n{number:04}\n"
        for number in range(2000)
    ]
    subprocess.run(
        ["git", "-C", str(harbour.folder), "fast-import", "--quiet"],
        input="".join(lines).encode(),
        check=True,
    )
    harbour.git("reset", "--quiet", "--hard")
    harbour.branch("alt", ("kran.gd", "1"), start="main~1999")
    began = time.monotonic()
    look = harbour.look(200)
    assert time.monotonic() - began < 5
    assert (len(look.log), look.more) == (200, True)
    [state] = look.branches
    assert (state.ahead, state.behind) == (1, 1999)
    # Der letzte Commit steht da, auch wenn er im Verlauf noch nicht zu sehen ist.
    assert state.last.title == "kran.gd 1"
    everything_there = harbour.look(5000)
    assert (len(everything_there.log), everything_there.more) == (2002, False)


def test_looking_writes_nothing(harbour: Harbour) -> None:
    """Auch kein neues Objekt beim Ausprobieren, und keine Sperre hält es auf."""
    harbour.with_remote()
    harbour.branch("kran", ("hafen.gd", changed(5, "Kran")))
    harbour.branch("licht", ("hafen.gd", changed(30, "Licht")))
    harbour.commit("hafen.gd", changed(5, "Boje"), 5)
    for lock in ("index.lock", "packed-refs.lock"):
        (harbour.folder / ".git" / lock).touch()
    before = everything(harbour.folder)
    states = harbour.states()
    assert [state.trial and state.trial.outcome for state in states.values()] == [
        Outcome.CONFLICT,
        Outcome.CLEAN,
    ]
    commit = states["kran"].last.id
    assert harbour.follower.content(commit).files
    assert harbour.follower.change(commit, "hafen.gd").text
    assert everything(harbour.folder) == before


type Ask = Callable[..., bytes]


def listening(monkeypatch: pytest.MonkeyPatch, asked: list[str], refuses: str = "") -> None:
    """Schreibt mit, was die Ansicht Git fragt. Was mit `refuses` zu tun hat, kann Git nicht."""
    for module in (git_branches, git_overlaps):
        ask: Ask = module.run_git

        def listen(folder: Path, *arguments: str, ask: Ask = ask, **more: Any) -> bytes:
            asked.append(arguments[0])
            if refuses and any(refuses in argument for argument in arguments):
                raise GitError("Git ist zu alt")
            return ask(folder, *arguments, **more)

        monkeypatch.setattr(module, "run_git", listen)


def test_nothing_is_asked_twice(harbour: Harbour, monkeypatch: pytest.MonkeyPatch) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    harbour.branch("licht", ("licht.gd", "1"))
    asked: list[str] = []
    listening(monkeypatch, asked)
    first = harbour.look()
    assert asked.count("merge-tree") == 2
    asked.clear()
    assert harbour.look() == first
    assert asked == []
    harbour.branch("boje", ("boje.gd", "1"))
    harbour.look()
    assert asked.count("merge-tree") == 1


def test_an_old_git_knows_less(harbour: Harbour, monkeypatch: pytest.MonkeyPatch) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    harbour.commit("neu.gd", "1", 9)
    listening(monkeypatch, [], refuses="ahead-behind")
    state = harbour.states()["kran"]
    assert (state.ahead, state.behind) == (1, 1)
    monkeypatch.undo()
    harbour.commit("neu.gd", "2", 10)
    listening(monkeypatch, [], refuses="merge-tree")
    assert harbour.states()["kran"].trial == Trial(Outcome.UNKNOWN)


ODD = "Ü b [x].gd" if sys.platform == "win32" else "Ü b\t[x].gd"
"""Git schreibt solche Namen in Anführungszeichen. Windows erlaubt keinen Tabulator darin."""


def test_what_a_commit_changes(harbour: Harbour) -> None:
    harbour.branch("kran", (ODD, "eins\nzwei\n"), ("bild.png", "\0\1"))
    harbour.git("rm", "--quiet", "kai.gd")
    harbour.git("commit", "--quiet", "-m", "Kai weg\n\n<b>Weil</b> er alt ist.\n", minute=3)
    log = {each.commit.title: each.commit.id for each in harbour.look().log}

    gone = harbour.follower.content(log["Kai weg"])
    assert gone.text == "Kai weg\n\n<b>Weil</b> er alt ist."
    assert gone.files == (ChangedFile("kai.gd", 0, 40),)
    assert "-Zeile 7\n" in harbour.follower.change(log["Kai weg"], "kai.gd").text

    odd = harbour.follower.content(log[f"{ODD} 1"])
    assert odd.files == (ChangedFile(ODD, 2, 0),)
    change = harbour.follower.change(odd.logged.commit.id, ODD)
    assert (change.text.endswith("+eins\n+zwei\n"), change.cut) == (True, False)
    [picture] = harbour.follower.content(log["bild.png 2"]).files
    assert picture == ChangedFile("bild.png", None, None)
    # Der allererste Commit hat keinen Vorgänger.
    assert len(harbour.follower.content(log["kai.gd 0"]).files) == 2


def test_a_picture_as_it_is_after_the_commit(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    harbour.branch("kran", ("art/ä [x].png", "\0eins"), ("art/ä [x].png", "\0zwei"))
    harbour.git("switch", "--quiet", "kran")
    harbour.git("rm", "--quiet", "art/ä [x].png")
    harbour.git("commit", "--quiet", "-m", "Weg", minute=3)
    log = {each.commit.title: each.commit.id for each in harbour.look().log}
    picture = harbour.follower.picture
    assert picture(log["art/ä [x].png 1"], "art/ä [x].png") == b"\0eins"
    assert picture(log["art/ä [x].png 2"], "art/ä [x].png") == b"\0zwei"
    # Gelöscht, nicht geändert, ein Ordner oder zu groß: Es gibt nichts zu zeigen.
    for title, path in (("Weg", "art/ä [x].png"), ("kai.gd 0", "weg.png"), ("Weg", "art")):
        with pytest.raises(UnknownCommitError):
            picture(log[title], path)
    monkeypatch.setattr(git_branches, "LARGEST_PICTURE", 4)
    with pytest.raises(UnknownCommitError):
        picture(log["art/ä [x].png 1"], "art/ä [x].png")


def test_a_huge_text_has_no_lines_to_show(harbour: Harbour) -> None:
    """Git vergleicht sie nicht Zeile für Zeile. Dann darf die Ansicht auch keine versprechen."""
    harbour.commit("welt.tscn", "x\n" * 2_200_000, 1)
    commit = harbour.look().log[0].commit.id
    assert harbour.follower.content(commit).files == (ChangedFile("welt.tscn", None, None),)


def test_a_merge_shows_what_it_brought(harbour: Harbour) -> None:
    harbour.branch("kran", ("kran.gd", "1"))
    harbour.commit("neu.gd", "1", 2)
    harbour.git("merge", "--quiet", "--no-ff", "kran", "-m", "Kran", minute=5)
    merge = harbour.look().log[0].commit.id
    assert [file.path for file in harbour.follower.content(merge).files] == ["kran.gd"]
    assert harbour.follower.change(merge, "kran.gd").text


def test_a_long_change_is_cut(harbour: Harbour, monkeypatch: pytest.MonkeyPatch) -> None:
    harbour.commit("lang.txt", "x\n" * 5000, 1)
    commit = harbour.look().log[0].commit.id
    change = harbour.follower.change(commit, "lang.txt")
    assert (change.text.count("\n"), change.cut) == (git_branches.MOST_LINES - 1, True)
    monkeypatch.setattr(git_branches, "MOST_CHARACTERS", 100)
    change = harbour.follower.change(commit, "lang.txt")
    assert (len(change.text), change.cut) == (100, True)


@pytest.mark.parametrize("commit", ["0" * 40, "main", "--all", "HEAD", ""])
def test_a_commit_that_is_not_there(harbour: Harbour, commit: str) -> None:
    with pytest.raises(UnknownCommitError):
        harbour.follower.content(commit)
    with pytest.raises(UnknownCommitError):
        harbour.follower.change(commit, "kai.gd")


def test_a_file_the_commit_does_not_change(harbour: Harbour) -> None:
    commit = harbour.look().log[0].commit.id
    with pytest.raises(UnknownCommitError):
        harbour.follower.change(commit, "gibt es nicht")


def test_no_program_of_the_project_runs(harbour: Harbour, tmp_path: Path) -> None:
    """Der Nutzer kann Programme eingetragen haben, die Git beim Vergleichen startet."""
    ran = tmp_path / "lief"
    program = f"sh -c 'touch \"{ran.as_posix()}\"'"
    harbour.commit(".gitattributes", "*.gd diff=eigen\n", 1)
    for key in ("diff.external", "diff.eigen.command", "diff.eigen.textconv"):
        harbour.git("config", key, program)
    harbour.commit("kai.gd", "neu\n", 2)
    commit = harbour.look().log[0].commit.id
    assert "+neu" in harbour.follower.change(commit, "kai.gd").text
    assert not ran.exists()


def test_without_git_it_says_why(own_settings: Path) -> None:
    folder = own_settings / "Leer"
    folder.mkdir()
    with pytest.raises(RepositoryError) as error:
        GitProject(folder, lambda: BEGIN).overview(10)
    assert said(error.value.why) == "der Ordner hat kein Git"
