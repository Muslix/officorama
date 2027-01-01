"""Zwei ändern dieselbe Datei: gefragt wird ein echtes kleines Repo (docs/spec.md, 3.4)."""

import contextlib
import os
import subprocess
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.buero.domain.overlaps import clashes
from officorama.buero.domain.readings import Checkout, Condition, Office
from officorama.git.adapters import git_overlaps, git_places, git_project
from officorama.git.adapters.git_project import GitProject
from officorama.git.domain.repository import Overlap, Repository, Strand
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError
from tests.unit.offices import person
from tests.unit.repo import BEGIN, Repo

YESTERDAY = BEGIN - timedelta(days=1)
NOW = BEGIN + timedelta(hours=5)
TEXT = "".join(f"Zeile {number}\n" for number in range(40))


class Harbour(Repo):
    """Drei Dateien auf `main` und die Worktrees `kran` und `licht`, beide von dort abgezweigt."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        for path in ("hafen.gd", "kai.gd", "spiele/insel/welt.gd"):
            write(self, path, TEXT + path)
        self.commit("LIESMICH.md", "1", 0)
        self.crane = self.worktree("kran")
        self.light = self.worktree("licht")
        self.project = GitProject(folder, lambda: NOW)

    def worktree(self, name: str, start: str = "main") -> Repo:
        path = self.folder / ".claude" / "worktrees" / name
        self.git("worktree", "add", "--quiet", "-b", name, str(path), start)
        worktree = object.__new__(Repo)
        worktree.folder = path
        return worktree

    def read(self) -> Repository:
        found = self.project.read(YESTERDAY)
        assert found
        return found

    def overlaps(self) -> dict[tuple[str, str], tuple[str, ...]]:
        """Je Paar die Dateien. Ein Branch heißt mit seinem Namen, ein Ordner in Klammern."""

        def name(strand: Strand) -> str:
            return strand.branch or f"({Path(strand.worktree or '').name})"

        found = self.read().overlaps
        named = {(name(row.one), name(row.other)): files(row) for row in found}
        assert len(named) == len(found)
        return named


def files(found: Overlap) -> tuple[str, ...]:
    return tuple(sorted({*found.conflicts, *found.uncommitted}))


def everything(folder: Path) -> dict[Path, tuple[int, bytes]]:
    found = [path for path in folder.rglob("*") if path.is_file()]
    return {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in found}


@pytest.fixture
def harbour(own_settings: Path) -> Harbour:
    return Harbour(own_settings / "Hafen")


def write(repo: Repo, path: str, text: str) -> None:
    (repo.folder / path).parent.mkdir(parents=True, exist_ok=True)
    # Wie `Repo.commit`: Mit den Zeilenenden von Windows hätte sich jede Zeile geändert.
    (repo.folder / path).write_text(text, newline="\n")


def test_nobody_is_in_the_way_of_anybody(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.light.commit("kai.gd", "2", 2)
    write(harbour, "neu.gd", "1")
    assert harbour.overlaps() == {}


def test_both_have_committed_the_same_files(harbour: Harbour) -> None:
    for number, worktree in enumerate((harbour.crane, harbour.light)):
        worktree.commit("kai.gd", f"{number}", 1)
        worktree.commit("hafen.gd", f"{number}", 2)
        worktree.commit(f"nur {number}.gd", "1", 3)
    [found] = harbour.read().overlaps
    assert (found.conflicts, found.uncommitted) == (("hafen.gd", "kai.gd"), ())
    assert found.tried
    assert (found.one.branch, found.other.branch) == ("kran", "licht")
    assert Path(found.one.worktree or "") == harbour.crane.folder


def test_what_is_not_committed_counts_too(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    write(harbour.light, "hafen.gd", "3")
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd",)}
    write(harbour, "hafen.gd", "4")
    assert harbour.overlaps() == {
        ("(Hafen)", "kran"): ("hafen.gd",),
        ("(Hafen)", "licht"): ("hafen.gd",),
        ("kran", "licht"): ("hafen.gd",),
    }
    harbour.git("checkout", "--", "hafen.gd")
    harbour.light.git("checkout", "--", "hafen.gd")
    assert harbour.overlaps() == {}


def test_a_renamed_file_is_still_the_same_work(harbour: Harbour) -> None:
    harbour.crane.git("mv", "hafen.gd", "port.gd")
    write(harbour.light, "hafen.gd", TEXT)
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd",)}
    harbour.crane.git("commit", "--quiet", "-m", "Umbenannt", minute=1)
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd",)}


@pytest.mark.parametrize("how", ["--no-ff", "--squash"])
def test_what_is_in_main_is_done(harbour: Harbour, how: str) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.git("merge", "--quiet", how, "kran", minute=2)
    if how == "--squash":
        harbour.git("commit", "--quiet", "-m", "Kran", minute=2)
    harbour.light.commit("hafen.gd", "3", 3)
    assert harbour.overlaps() == {}
    harbour.crane.commit("hafen.gd", "4", 4)
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd",)}


def test_a_branch_without_a_worktree(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.git("worktree", "remove", str(harbour.crane.folder))
    write(harbour.light, "hafen.gd", "3")
    [found] = harbour.read().overlaps
    assert (found.one.branch, found.other) == ("licht", Strand("kran"))


def test_a_deleted_worktree_leaves_its_branch(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.crane.folder.rename(harbour.folder.parent / "umgezogen")
    harbour.light.commit("hafen.gd", "3", 2)
    [found] = harbour.read().overlaps
    assert found.other == Strand("kran")


def test_the_main_branch_may_be_called_master_or_be_missing(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.light.commit("hafen.gd", "3", 2)
    write(harbour.crane, "kai.gd", "2")
    write(harbour.light, "kai.gd", "3")
    harbour.git("branch", "--move", "main", "master")
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd", "kai.gd")}
    # Ohne Hauptbranch weiß niemand, was offen ist. Uncommittetes ist es immer.
    harbour.git("branch", "--move", "master", "stamm")
    assert harbour.overlaps() == {("kran", "licht"): ("kai.gd",)}


def test_a_folder_without_git_and_one_without_commits(own_settings: Path) -> None:
    (own_settings / "Verein").mkdir()
    assert GitProject(own_settings / "Verein", lambda: NOW).read(YESTERDAY) is None
    empty = Repo(own_settings / "Neu")
    write(empty, "idee.txt", "1")
    found = GitProject(empty.folder, lambda: NOW).read(YESTERDAY)
    assert found
    assert found.overlaps == ()


def test_a_branch_with_a_history_of_its_own_is_never_merged(harbour: Harbour) -> None:
    harbour.git("switch", "--quiet", "--orphan", "gh-pages")
    harbour.commit("hafen.gd", "Seite", 1)
    harbour.git("switch", "--quiet", "main")
    harbour.crane.commit("hafen.gd", "2", 2)
    assert harbour.overlaps() == {}


def test_whoever_builds_on_another_branch_is_not_in_its_way(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    greifer = harbour.worktree("greifer", "kran")
    assert harbour.overlaps() == {}
    greifer.commit("hafen.gd", "3", 2)
    assert harbour.overlaps() == {}
    # Erst wenn auch der andere dort weitermacht.
    harbour.crane.commit("kai.gd", "2", 3)
    assert harbour.overlaps() == {}
    write(harbour.crane, "hafen.gd", "4")
    assert harbour.overlaps() == {("greifer", "kran"): ("hafen.gd",)}
    harbour.crane.commit("hafen.gd", "4", 4)
    assert harbour.overlaps() == {("greifer", "kran"): ("hafen.gd",)}


def test_two_that_have_merged_each_other_share_no_beginning_with_main(harbour: Harbour) -> None:
    """Zwei Anfänge, die `main` später beide aufnimmt: Mit ihm haben sie etwas gemeinsam,
    miteinander nicht."""
    for name, minute in (("eins", 1), ("zwei", 2)):
        harbour.git("switch", "--quiet", "--orphan", name)
        harbour.commit(f"{name}.gd", "1", minute)
        harbour.git("switch", "--quiet", "main")
        harbour.git("merge", "--quiet", "--allow-unrelated-histories", "-m", name, name, minute=3)
    for name in ("eins", "zwei"):
        harbour.git("switch", "--quiet", name)
        harbour.commit("hafen.gd", name, 4)
    harbour.git("switch", "--quiet", "main")
    assert harbour.overlaps() == {("eins", "zwei"): ("hafen.gd",)}


def test_detached_work_has_no_branch(harbour: Harbour) -> None:
    harbour.crane.git("switch", "--quiet", "--detach")
    write(harbour.light, "hafen.gd", "3")
    assert harbour.overlaps() == {}
    harbour.crane.commit("hafen.gd", "2", 1)
    assert harbour.overlaps() == {("(kran)", "licht"): ("hafen.gd",)}


@pytest.mark.parametrize("branch", ["kran", None])
def test_in_the_middle_of_a_rebase_it_is_still_the_same_branch(
    harbour: Harbour, branch: str | None
) -> None:
    harbour.crane.commit("kai.gd", "2", 1)
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.commit("hafen.gd", "3", 2)
    if branch is None:
        harbour.crane.git("switch", "--quiet", "--detach")
        harbour.git("branch", "--delete", "--force", "kran")
    with pytest.raises(subprocess.CalledProcessError):
        harbour.crane.git("rebase", "main", minute=3)
    write(harbour.light, "kai.gd", "3")
    assert harbour.overlaps() == {(branch or "(kran)", "licht"): ("kai.gd",)}


def test_in_the_middle_of_a_merge_only_the_own_changes_count(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    for minute, path in enumerate(("hafen.gd", "kai.gd", "LIESMICH.md"), 2):
        harbour.commit(path, "3", minute)
    for path in ("kai.gd", "LIESMICH.md"):
        write(harbour.light, path, "4")
    with contextlib.suppress(subprocess.CalledProcessError):
        harbour.crane.git("merge", "main", minute=5)
    # `kai.gd` und `LIESMICH.md` kommen von `main` und sind dort fertig.
    assert harbour.overlaps() == {}
    write(harbour.crane, "kai.gd", "5")
    assert harbour.overlaps() == {("kran", "licht"): ("kai.gd",)}


def test_a_new_folder_counts_with_the_files_in_it(harbour: Harbour) -> None:
    write(harbour.crane, "schiff/deck/mast.gd", "1")
    write(harbour.crane, "schiff/bug.gd", "1")
    write(harbour.light, "schiff/heck.gd", "2")
    assert harbour.overlaps() == {}
    write(harbour.light, "schiff/deck/mast.gd", "2")
    assert harbour.overlaps() == {("kran", "licht"): ("schiff/deck/mast.gd",)}
    harbour.light.commit("schiff/bug.gd", "2", 1)
    both = ("schiff/bug.gd", "schiff/deck/mast.gd")
    assert harbour.overlaps() == {("kran", "licht"): both}
    # Ein fremdes Repo darin bleibt, was es ist.
    for worktree in (harbour.crane, harbour.light):
        Repo(worktree.folder / "fremd").commit("hafen.gd", "1", 1)
    assert harbour.overlaps() == {("kran", "licht"): both}


def test_a_new_folder_nobody_can_list_does_not_stop_everything(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    ask = git_overlaps.run_git

    def slow(
        folder: Path, *arguments: str, patience: float, nothing: int = 0, **places: Any
    ) -> bytes:
        if arguments[0] == "ls-files":
            raise GitError("Git antwortet nach 8 Sekunden nicht")
        return ask(folder, *arguments, patience=patience, nothing=nothing, **places)

    monkeypatch.setattr(git_overlaps, "run_git", slow)
    for worktree in (harbour.crane, harbour.light):
        write(worktree, "ausgabe/bild.png", "1")
        write(worktree, "hafen.gd", "2")
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd",)}


def test_nothing_is_written_while_looking_closer(harbour: Harbour) -> None:
    """Auch nicht mitten in einer Zusammenführung, wenn der Index veraltet ist."""
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.commit("hafen.gd", "3", 2)
    with pytest.raises(subprocess.CalledProcessError):
        harbour.crane.git("merge", "main", minute=3)
    write(harbour.light, "hafen.gd", "4")
    for worktree in (harbour.crane, harbour.light):
        write(worktree, "schiff/bug.gd", "1")
    (harbour.crane.folder / "kai.gd").touch()
    for lock in ("index.lock", "worktrees/kran/index.lock", "worktrees/licht/index.lock"):
        (harbour.folder / ".git" / lock).touch()
    before = everything(harbour.folder)
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd", "schiff/bug.gd")}
    assert everything(harbour.folder) == before


def test_an_office_in_a_subfolder_sees_only_its_own_files(harbour: Harbour) -> None:
    for number, worktree in enumerate((harbour.crane, harbour.light)):
        worktree.commit("hafen.gd", f"{number}", 1)
    harbour.project = GitProject(harbour.folder / "spiele" / "insel", lambda: NOW)
    assert harbour.overlaps() == {}
    for number, worktree in enumerate((harbour.crane, harbour.light)):
        worktree.commit("spiele/insel/welt.gd", f"{number}", 2)
    assert harbour.overlaps() == {("kran", "licht"): ("welt.gd",)}


def test_git_is_only_asked_again_about_what_is_new(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    ask = git_overlaps.run_git

    def counting(
        folder: Path, *arguments: str, patience: float, nothing: int = 0, **places: Any
    ) -> bytes:
        asked.append(arguments[0])
        return ask(folder, *arguments, patience=patience, nothing=nothing, **places)

    monkeypatch.setattr(git_overlaps, "run_git", counting)
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.light.commit("hafen.gd", "3", 1)
    expected = {("kran", "licht"): ("hafen.gd",)}
    assert harbour.overlaps() == expected
    first = len(asked)
    assert harbour.overlaps() == expected
    assert len(asked) == first
    harbour.light.commit("kai.gd", "3", 2)
    assert harbour.overlaps() == expected
    assert len(asked) - first < first


def test_a_round_in_which_nothing_moved_asks_git_as_little_as_possible(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unter Windows prüft der Virenschutz jeden Start eines Programms."""
    harbour.git("update-ref", "refs/remotes/origin/main", "main")
    for worktree in (harbour, harbour.crane, harbour.light):
        write(worktree, "kai.gd", worktree.folder.name)
    before = harbour.overlaps()
    asked: list[str] = []

    def counted(
        folder: Path, *arguments: str, patience: float, nothing: int = 0, **places: Any
    ) -> bytes:
        asked.append(arguments[0])
        return run_git(folder, *arguments, patience=patience, nothing=nothing, **places)

    for module in (git_project, git_places, git_overlaps):
        monkeypatch.setattr(module, "run_git", counted)
    assert harbour.overlaps() == before
    assert len(before) == 3
    assert asked == ["rev-parse", "worktree", "for-each-ref", "status", "status", "status"]


def at_line(number: int, words: str) -> str:
    lines = (TEXT + "hafen.gd").split("\n")
    return "\n".join([*lines[:number], words, *lines[number + 1 :]])


def test_the_same_file_without_a_conflict_is_nothing(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", at_line(3, "Kran"), 1)
    harbour.light.commit("hafen.gd", at_line(30, "Licht"), 2)
    assert harbour.overlaps() == {}
    # Uncommittetes kann Git noch nicht zusammenführen.
    write(harbour.light, "hafen.gd", at_line(31, "Licht"))
    [found] = harbour.read().overlaps
    assert (found.conflicts, found.uncommitted) == ((), ("hafen.gd",))


def test_only_the_files_with_a_conflict_are_named(harbour: Harbour) -> None:
    for number, worktree in enumerate((harbour.crane, harbour.light)):
        worktree.commit("hafen.gd", at_line(3 + 20 * number, "Neu"), 1)
        worktree.commit("kai.gd", f"{number}", 2)
    assert harbour.overlaps() == {("kran", "licht"): ("kai.gd",)}


def test_a_renamed_file_collides_where_it_is_now(harbour: Harbour) -> None:
    harbour.crane.git("mv", "hafen.gd", "port.gd")
    harbour.crane.commit("port.gd", at_line(3, "Kran"), 1)
    harbour.light.commit("hafen.gd", at_line(3, "Licht"), 2)
    assert harbour.overlaps() == {("kran", "licht"): ("port.gd",)}


def test_a_conflict_with_what_is_done_in_main_is_not_theirs(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.git("merge", "--quiet", "--squash", "kran")
    harbour.git("commit", "--quiet", "-m", "Kran", minute=2)
    harbour.crane.commit("kai.gd", "2", 3)
    for path in ("hafen.gd", "kai.gd"):
        harbour.light.commit(path, "3", 4)
    assert harbour.overlaps() == {("kran", "licht"): ("kai.gd",)}


# Unter Windows kann kein Ordner einen Doppelpunkt im Namen haben.
@pytest.mark.parametrize("name", ["Hafen; alt"] + ["Hafen: alt"] * (os.name != "nt"))
def test_trying_a_merge_leaves_nothing_behind(
    own_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Weder neue Objekte im Repo noch einen Ordner daneben. Auch ein eigenes Programm zum
    Zusammenführen läuft dabei nicht."""
    harbour = Harbour(own_settings / name)
    ran = harbour.folder.parent / "lief"
    harbour.git("config", "merge.eigenes.driver", f"touch '{ran.as_posix()}'")
    harbour.commit(".gitattributes", "*.gd merge=eigenes", 0)
    for number, worktree in enumerate((harbour.crane, harbour.light)):
        worktree.git("merge", "--quiet", "main")
        worktree.commit("hafen.gd", f"{number}", 1)
    aside = tmp_path / "zwischen"
    aside.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(aside))
    before = everything(harbour.folder)
    assert harbour.overlaps() == {("kran", "licht"): ("hafen.gd",)}
    assert everything(harbour.folder) == before
    assert list(aside.iterdir()) == []
    assert not ran.exists()


def test_when_git_cannot_try_it_the_names_have_to_do(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vor 2.38 kennt Git das nicht. Gefragt wird es trotzdem nur einmal je Paar von Commits."""
    asked: list[str] = []
    ask = git_overlaps.run_git

    def old(
        folder: Path, *arguments: str, patience: float, nothing: int = 0, **places: Any
    ) -> bytes:
        asked.append(arguments[0])
        if arguments[0] == "merge-tree":
            raise GitError("Git meldet: usage: git merge-tree <base-tree> <branch1> <branch2>")
        return ask(folder, *arguments, patience=patience, nothing=nothing, **places)

    monkeypatch.setattr(git_overlaps, "run_git", old)
    harbour.crane.commit("hafen.gd", at_line(3, "Kran"), 1)
    harbour.light.commit("hafen.gd", at_line(30, "Licht"), 2)
    for _ in range(2):
        [found] = harbour.read().overlaps
        assert (found.conflicts, found.tried) == (("hafen.gd",), False)
    assert asked.count("merge-tree") == 1


def warned(harbour: Harbour, *folders: Path, away: Path | None = None) -> list[tuple[str, ...]]:
    """Wovor das Büro warnt, wenn in diesen Ordnern jemand arbeitet."""
    people = [person(f"p{number}", folder=str(folder)) for number, folder in enumerate(folders)]
    if away:
        people.append(person("weg", folder=str(away), condition=Condition.AWAY))
    office = Office("hafen", "Hafen", str(harbour.folder))
    return [
        clash.files for clash in clashes(office, Checkout(harbour.read()), people) if clash.files
    ]


def test_a_conflict_only_in_a_file_everybody_changes_is_nothing(harbour: Harbour) -> None:
    for number, worktree in enumerate((harbour.crane, harbour.light)):
        worktree.commit("docs/team/RUECKBLICK.md", f"{number}", 1)
        worktree.commit("hafen.gd", at_line(3 + 20 * number, "Neu"), 2)
    assert harbour.overlaps() == {("kran", "licht"): ("docs/team/RUECKBLICK.md",)}
    assert warned(harbour, harbour.crane.folder, harbour.light.folder) == []


def test_uncommitted_work_counts_only_while_somebody_is_on_both_sides(harbour: Harbour) -> None:
    crane, light, main = harbour.crane.folder, harbour.light.folder, harbour.folder
    write(harbour.crane, "hafen.gd", "2")
    write(harbour.light, "hafen.gd", "3")
    assert warned(harbour, crane, light) == [("hafen.gd",)]
    assert warned(harbour, crane) == []
    assert warned(harbour, crane, main, away=light) == []
    harbour.light.git("checkout", "--", "hafen.gd")
    write(harbour, "hafen.gd", "4")
    assert warned(harbour, crane) == []
    assert warned(harbour, crane, main) == [("hafen.gd",)]


def test_a_conflict_between_commits_counts_without_anybody_there(harbour: Harbour) -> None:
    for number, worktree in enumerate((harbour.crane, harbour.light)):
        worktree.commit("hafen.gd", f"{number}", 1)
        write(worktree, "kai.gd", f"{number}")
    assert warned(harbour) == [("hafen.gd",)]
    assert warned(harbour, harbour.crane.folder, harbour.light.folder) == [("hafen.gd", "kai.gd")]


# Was jeder anders hat als der Hauptbranch, auch wo sich nichts überschneidet


def touched(harbour: Harbour) -> dict[str, tuple[list[str], list[str]]]:
    """Je Branch oder Ordner, was committet ist und was nicht."""
    return {
        each.strand.branch or Path(each.strand.worktree or "").name: (
            sorted(each.committed),
            sorted(each.uncommitted),
        )
        for each in harbour.read().touched
    }


def test_every_branch_says_what_it_changed(harbour: Harbour) -> None:
    assert touched(harbour) == {}
    harbour.crane.commit("hafen.gd", "2", 1)
    write(harbour.crane, "kai.gd", "2")
    write(harbour, "kai.gd", "3")
    assert touched(harbour) == {
        "Hafen": ([], ["kai.gd"]),
        "kran": (["hafen.gd"], ["kai.gd"]),
    }
    harbour.git("checkout", "--", "kai.gd")
    harbour.git("worktree", "remove", "--force", str(harbour.crane.folder))
    assert touched(harbour) == {"kran": (["hafen.gd"], [])}
    harbour.git("merge", "--quiet", "kran", minute=2)
    assert touched(harbour) == {}


def test_a_renamed_file_is_named_old_and_new(harbour: Harbour) -> None:
    harbour.crane.git("mv", "hafen.gd", "port.gd")
    assert touched(harbour) == {"kran": ([], ["hafen.gd", "port.gd"])}
    harbour.crane.git("commit", "--quiet", "-m", "Umbenannt", minute=1)
    assert touched(harbour) == {"kran": (["hafen.gd", "port.gd"], [])}


def test_a_new_folder_is_named_even_if_nobody_looked_inside(harbour: Harbour) -> None:
    write(harbour.crane, "schiff/bug.gd", "1")
    assert touched(harbour) == {"kran": ([], ["schiff/"])}
    harbour.light.commit("schiff/heck.gd", "1", 1)
    assert touched(harbour) == {
        "kran": ([], ["schiff/bug.gd"]),
        "licht": (["schiff/heck.gd"], []),
    }


def test_what_a_merge_brings_in_nobody_changed_here(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.commit("hafen.gd", "3", 2)
    harbour.commit("kai.gd", "3", 3)
    with pytest.raises(subprocess.CalledProcessError):
        harbour.crane.git("merge", "main", minute=4)
    # `kai.gd` ist dort fertig. An `hafen.gd` löst noch jemand den Konflikt.
    assert touched(harbour) == {"kran": (["hafen.gd"], ["hafen.gd"])}


def test_an_office_in_a_subfolder_names_files_from_there(harbour: Harbour) -> None:
    harbour.crane.commit("hafen.gd", "2", 1)
    harbour.light.commit("spiele/insel/welt.gd", "2", 1)
    harbour.project = GitProject(harbour.folder / "spiele" / "insel", lambda: NOW)
    assert touched(harbour) == {"licht": (["welt.gd"], [])}
