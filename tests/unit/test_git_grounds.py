"""Ein eigener Ordner für eine Karte, an echten kleinen Repos (ADR 0083)."""

import shutil
from dataclasses import replace
from pathlib import Path
from threading import Event

import pytest

from officorama.buero.domain.commits import card_of_branch
from officorama.git.adapters import git_grounds
from officorama.git.adapters.errands import Said
from officorama.git.adapters.git_grounds import GitGrounds
from officorama.git.domain.ground import Ground, GroundError
from officorama.git.domain.merging import Failure, MergeError
from officorama.shared.language import sentence
from tests.unit.repo import Repo
from tests.unit.test_git_merging import Yard, git

NAME = "karte-7-steg"


class Site:
    def __init__(self, repo: Repo, grounds: GitGrounds | None = None) -> None:
        self.repo, self.grounds = repo, grounds or GitGrounds()

    def lay(self, name: str = NAME, number: int = 7) -> Ground:
        return self.grounds.lay(
            str(self.repo.folder), name, lambda branch: card_of_branch(branch) == number
        )

    def refuses(self, name: str = NAME, number: int = 7) -> str:
        before = self.picture()
        with pytest.raises(GroundError) as caught:
            self.lay(name, number)
        assert self.picture() == before
        return str(caught.value)

    def picture(self) -> tuple[str, str]:
        folder = self.repo.folder
        return git(folder, "for-each-ref"), git(folder, "worktree", "list", "--porcelain")


@pytest.fixture
def yard(tmp_path: Path) -> Yard:
    return Yard(tmp_path / "Hafen")


def test_it_begins_with_the_newest_main_branch_this_computer_knows(yard: Yard) -> None:
    yard.commit("neu.gd", "1", 5)
    yard.git("push", "--quiet", "origin", "main")
    newest = yard.head()
    yard.git("reset", "--quiet", "--hard", "HEAD~1")  # Der lokale hinkt hinterher.
    ground = Site(yard).lay()
    assert Path(ground.folder) == yard.folder / ".claude" / "worktrees" / NAME
    assert git(Path(ground.folder), "rev-parse", "HEAD").strip() == ground.commit == newest
    assert git(Path(ground.folder), "branch", "--show-current").strip() == NAME
    assert ground.begins == ground.folder
    assert "[origin" not in git(yard.folder, "branch", "-vv")  # Sonst pushte sie dorthin.


def test_unfinished_work_on_the_card_is_named_instead_of_starting_beside_it(yard: Yard) -> None:
    assert "karte-12-kran" in Site(yard).refuses("karte-12-anders", 12)


def test_a_merged_branch_does_not_stand_in_the_way(yard: Yard) -> None:
    yard.git("merge", "--quiet", "--no-ff", "-m", "Karte 12", "karte-12-kran")
    assert Site(yard).lay("karte-12-kran", 12).branch == "karte-12-kran-2"


def test_a_folder_that_is_there_stays_untouched(yard: Yard) -> None:
    old = yard.folder / ".claude" / "worktrees" / NAME
    old.mkdir(parents=True)
    (old / "notiz.txt").write_text("meins", encoding="utf-8")
    assert Site(yard).lay().branch == f"{NAME}-2"
    assert (old / "notiz.txt").read_text(encoding="utf-8") == "meins"


def test_when_nobody_came_everything_is_as_before(yard: Yard) -> None:
    site = Site(yard)
    before = site.picture()
    site.grounds.clear(site.lay())
    assert site.picture() == before


def test_what_lies_in_it_is_never_thrown_away(yard: Yard) -> None:
    site = Site(yard)
    ground = site.lay()
    (Path(ground.folder) / "neu.gd").write_text("Arbeit", encoding="utf-8")
    before = site.picture()
    site.grounds.clear(ground)
    assert site.picture() == before
    assert (Path(ground.folder) / "neu.gd").exists()


def test_where_nobody_began_the_next_try_goes_on(yard: Yard) -> None:
    """Der Start scheiterte erst im Fenster: Ordner und Branch stehen noch."""
    site = Site(yard)
    first = site.lay()
    again = site.lay("karte-7-anders")
    assert again == replace(first, is_new=False)
    # Der Hauptbranch lief weiter, und das mehr als einmal.
    for number in range(2):
        yard.commit(f"neu{number}.gd", "1", 5 + number)
        assert site.lay().commit == yard.head()
        assert (Path(first.folder) / f"neu{number}.gd").exists()
    before = site.picture()
    site.grounds.clear(site.lay())
    assert site.picture() == before


def test_where_somebody_sits_or_began_nobody_else_starts(yard: Yard) -> None:
    site = Site(yard)
    ground = site.lay()
    with pytest.raises(GroundError, match=NAME):
        site.grounds.lay(str(yard.folder), NAME, lambda each: each == NAME, [ground.begins])
    file = Path(ground.folder) / "neu.gd"
    file.write_text("Arbeit", encoding="utf-8")
    assert NAME in site.refuses()
    git(Path(ground.folder), "add", "neu.gd")
    git(Path(ground.folder), "commit", "--quiet", "-m", "Arbeit")
    assert NAME in site.refuses()
    git(Path(ground.folder), "reset", "--quiet", "--hard", "HEAD~1")  # Es gab sie trotzdem.
    assert NAME in site.refuses()


def test_a_branch_from_before_that_cannot_follow_is_named(yard: Yard) -> None:
    site = Site(yard)
    site.lay()
    yard.git("commit", "--quiet", "--amend", "-m", "Umgeschrieben")
    assert NAME in site.refuses()


def test_a_branch_that_is_only_on_the_other_side_counts(yard: Yard) -> None:
    yard.git("push", "--quiet", "origin", f"karte-12-kran:{NAME}")
    yard.git("fetch", "--quiet", "origin")
    site = Site(yard)
    assert f"origin/{NAME}" in site.refuses("karte-7-anders")
    # Auch der Name ist vergeben, wenn er zu etwas anderem gehört.
    assert site.lay(NAME, 99).branch == f"{NAME}-2"


def test_without_git_or_a_main_branch_it_says_so(tmp_path: Path) -> None:
    with pytest.raises(GroundError):
        GitGrounds().lay(str(tmp_path), NAME, lambda _: False)
    repo = Repo(tmp_path / "leer")
    assert "main" in Site(repo).refuses()


def test_a_link_out_of_the_project_is_not_followed(yard: Yard, tmp_path: Path) -> None:
    (tmp_path / "woanders").mkdir()
    try:
        (yard.folder / ".claude").symlink_to(tmp_path / "woanders", target_is_directory=True)
    except OSError:
        pytest.skip("Windows erlaubt Verknüpfungen nur mit eigenem Recht")
    assert ".claude/worktrees" in Site(yard).refuses()
    assert not list((tmp_path / "woanders").iterdir())


def test_what_git_complains_about_reaches_the_user(yard: Yard) -> None:
    (yard.folder / ".claude").write_text("eine Datei", encoding="utf-8")
    assert Site(yard).refuses()


def test_a_project_in_a_subfolder_begins_there(yard: Yard) -> None:
    yard.commit("spiel/kran.gd", "1", 5)
    ground = Site(yard).grounds.lay(str(yard.folder / "spiel"), NAME, lambda _: False)
    assert Path(ground.folder) == yard.folder / "spiel" / ".claude" / "worktrees" / NAME
    assert Path(ground.begins) == Path(ground.folder) / "spiel"
    assert (Path(ground.begins) / "kran.gd").exists()


def dies_while_checking_out(monkeypatch: pytest.MonkeyPatch) -> None:
    """Git stirbt mitten im Auschecken: Der Ordner ist halb, gesperrt und bekannt."""
    real = git_grounds.writing

    def slow(folder: Path, patience: float, stopped: Event | None, *arguments: str) -> Said:
        said = real(folder, patience, stopped, *arguments)
        if arguments[:2] == ("worktree", "add"):
            half = folder / ".claude" / "worktrees" / NAME
            (half / "kran.gd").unlink(missing_ok=True)
            (half / "halb.bin").write_text("halb", encoding="utf-8")
            git(folder, "worktree", "lock", "--reason", "initializing", str(half))
            raise MergeError(Failure.SLOW, sentence("git.slow", seconds=1))
        return said

    monkeypatch.setattr(git_grounds, "writing", slow)


def test_what_took_too_long_leaves_nothing_and_can_be_tried_again(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    dies_while_checking_out(monkeypatch)
    site = Site(yard)
    assert site.refuses()
    assert not (yard.folder / ".claude" / "worktrees" / NAME).exists()
    monkeypatch.undo()
    assert site.lay().branch == NAME


def test_cleaning_up_forgets_no_other_worktree(
    yard: Yard, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Einer liegt auf einer Platte, die gerade fehlt. Danach geht es dort weiter wie zuvor."""
    away, unplugged = tmp_path / "platte", tmp_path / "abgezogen"
    yard.git("worktree", "add", "--quiet", "-b", "fremd", str(away))
    (away / "neu.gd").write_text("Arbeit", encoding="utf-8")
    git(away, "add", "neu.gd")
    away.rename(unplugged)
    dies_while_checking_out(monkeypatch)
    assert Site(yard).refuses()
    unplugged.rename(away)
    assert git(away, "status", "--porcelain").strip() == "A  neu.gd"


def test_git_really_stopped_leaves_nothing(yard: Yard) -> None:
    assert Site(yard, GitGrounds(patience=0)).refuses()
    assert Site(yard).lay().branch == NAME


def test_what_cannot_be_removed_is_named(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    """Der Virenschutz hält den halben Ordner offen."""
    dies_while_checking_out(monkeypatch)

    def held(*_: object, **__: object) -> None:
        return

    monkeypatch.setattr(shutil, "rmtree", held)
    with pytest.raises(GroundError) as caught:
        Site(yard).lay()
    said = str(caught.value)
    assert str(yard.folder / ".claude" / "worktrees" / NAME) in said
    assert "von Hand" in said


def test_somebody_elses_branch_of_the_same_moment_stays(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Er entsteht, nachdem das Büro nachsah, und am selben Commit."""
    real = git_grounds.writing

    def beaten(folder: Path, patience: float, stopped: Event | None, *arguments: str) -> Said:
        if arguments[:2] == ("update-ref", "--create-reflog"):
            yard.git("branch", NAME, "main")
        return real(folder, patience, stopped, *arguments)

    monkeypatch.setattr(git_grounds, "writing", beaten)
    with pytest.raises(GroundError):
        Site(yard).lay()
    assert NAME in git(yard.folder, "branch", "--list", NAME)
    assert not (yard.folder / ".claude" / "worktrees" / NAME).exists()
