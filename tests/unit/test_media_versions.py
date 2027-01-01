"""Frühere Fassungen aus einem echten Git: was zur Wahl steht und was herauskommt."""

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from officorama.mediathek.adapters import git_versions
from officorama.mediathek.adapters.git_versions import GitVersions
from officorama.mediathek.domain.media import File
from officorama.mediathek.domain.refusals import GoneError, UnreadableError
from officorama.mediathek.domain.versions import Past, Version, renamed
from officorama.mediathek.ports.versions import NoVersions
from officorama.shared.git_command import GitError
from officorama.shared.language import sentence
from tests.unit.media import file, picture, put
from tests.unit.repo import Repo

ROVER = "assets/units/rover"


class Shelf:
    def __init__(self, folder: Path) -> None:
        self.repo = Repo(folder / "Hafen")
        self.cache = folder / "eigenes" / "frueher"
        self.versions = GitVersions(self.repo.folder, self.cache)

    def past(self, path: str, *others: str) -> Past:
        return self.versions.past(file(path), [file(each) for each in (path, *others)])

    def content(self, version: Version) -> bytes:
        with self.versions.open(version.commit, version.path).data as data:
            return data.read()

    def contents(self, versions: Sequence[Version]) -> list[bytes]:
        return [self.content(version) for version in versions]

    def branch(self, name: str, path: str, data: bytes | None, minute: float) -> None:
        """Ein Commit auf einem neuen Branch; danach liegt wieder `main` im Ordner."""
        self.repo.git("switch", "--quiet", "--create", name)
        self.repo.commit(path, data, minute)
        self.repo.git("switch", "--quiet", "main")


@pytest.fixture
def shelf(own_settings: Path) -> Shelf:
    return Shelf(own_settings)


def test_the_versions_before_the_one_in_the_folder(shelf: Shelf) -> None:
    for minute, data in enumerate((b"eins", b"zwei", b"drei")):
        shelf.repo.commit("art/a.png", data, minute)
    shelf.repo.commit("b.png", b"anderes", 9)
    past = shelf.past("art/a.png")
    assert shelf.contents(past.earlier) == [b"zwei", b"eins"]
    assert [version.made.title for version in past.earlier] == ["art/a.png 1", "art/a.png 0"]
    assert past.branches == ()
    # Was noch nicht committet ist, vergleicht er zuerst mit dem letzten Commit.
    put(shelf.repo.folder, "art/a.png", data=b"vier")
    assert shelf.contents(shelf.past("art/a.png").earlier) == [b"drei", b"zwei", b"eins"]


def test_a_new_file_has_no_past(shelf: Shelf) -> None:
    assert shelf.past("a.png") == Past()  # Noch gar kein Commit.
    shelf.repo.commit("a.png", b"eins", 0)
    assert shelf.past("a.png") == Past()
    put(shelf.repo.folder, "neu.png")
    assert shelf.past("neu.png") == Past()


def test_a_file_that_was_gone_for_a_while(shelf: Shelf) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.repo.commit("a.png", None, 1)
    put(shelf.repo.folder, "a.png", data=b"wieder")
    assert shelf.contents(shelf.past("a.png").earlier) == [b"eins"]


def test_a_renamed_file_keeps_its_past(shelf: Shelf) -> None:
    first, second = picture(40, 40), picture(40, 41)
    shelf.repo.commit("roh/kran alt.png", first, 0)
    shelf.repo.commit("roh/kran alt.png", second, 1)
    (shelf.repo.folder / "art").mkdir()
    shelf.repo.git("mv", "roh/kran alt.png", "art/kran.png")
    shelf.repo.git("commit", "--quiet", "-m", "umbenannt", minute=2)
    [before] = shelf.past("art/kran.png").earlier
    # Das Umbenennen selbst ist keine andere Fassung.
    assert (before.path, shelf.content(before)) == ("roh/kran alt.png", first)


def test_an_office_in_a_folder_of_the_repo(shelf: Shelf) -> None:
    shelf.repo.commit("spiel/a.png", b"eins", 0)
    shelf.repo.commit("spiel/a.png", b"zwei", 1)
    shelf.branch("rot", "spiel/a.png", b"rot", 2)
    shelf.versions = GitVersions(shelf.repo.folder / "spiel", shelf.cache)
    past = shelf.past("a.png")
    assert shelf.contents((*past.earlier, *past.branches)) == [b"eins", b"rot"]
    assert [each.path for each in shelf.versions.beside(past.earlier[0].commit, "")] == ["a.png"]


def test_a_newer_version_in_a_branch(shelf: Shelf) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.repo.commit("weg.png", b"eins, aber anders", 1)
    shelf.branch("grafik/rot", "a.png", b"rot", 2)
    shelf.branch("nur-anderes", "b.png", b"b", 3)
    shelf.branch("ohne", "weg.png", None, 4)
    head = shelf.repo.head()
    [found] = shelf.past("a.png").branches
    assert (found.branch, found.made.title) == ("grafik/rot", "a.png 2")
    assert shelf.content(found) == b"rot"
    assert shelf.past("weg.png").branches == ()
    # Dafür hat niemand etwas ausgecheckt.
    assert (shelf.repo.head(), (shelf.repo.folder / "a.png").read_bytes()) == (head, b"eins")


def test_only_a_branch_has_the_file(shelf: Shelf) -> None:
    """In der Mediathek steht nur, was im Ordner liegt. Auch wer den Namen errät, bekommt nichts."""
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.branch("neu", "b.png", b"nur hier", 1)
    assert shelf.past("b.png") == Past()


def test_a_branch_that_renames_and_one_without_common_history(shelf: Shelf) -> None:
    before, after = picture(60, 60), picture(60, 61)
    shelf.repo.commit("a.png", before + bytes(400), 0)
    shelf.repo.git("switch", "--quiet", "--create", "umbau")
    shelf.repo.git("mv", "a.png", "b.png")
    shelf.repo.commit("b.png", after + bytes(400), 1)
    shelf.repo.git("switch", "--quiet", "--orphan", "fremd")
    shelf.repo.commit("a.png", b"fremd", 2)
    shelf.repo.git("switch", "--quiet", "main")
    [found] = shelf.past("a.png").branches
    assert (found.branch, found.path) == ("umbau", "b.png")
    assert shelf.content(found) == after + bytes(400)


def test_a_squashed_branch_has_nothing_newer(shelf: Shelf) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.branch("fertig", "a.png", b"zwei", 1)
    assert len(shelf.past("a.png").branches) == 1
    shelf.repo.commit("a.png", b"zwei", 2)
    assert shelf.past("a.png").branches == ()
    shelf.repo.commit("a.png", b"drei", 3)
    assert shelf.past("a.png").branches == ()


def test_after_a_merge_nothing_offered_looks_like_now(shelf: Shelf) -> None:
    """Der jüngste Commit ist nicht immer das, was im Ordner liegt."""
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.branch("rot", "a.png", b"rot", 1)
    shelf.repo.commit("a.png", b"main", 2)
    shelf.repo.git("merge", "--quiet", "-X", "theirs", "-m", "gemischt", "rot", minute=3)
    assert (shelf.repo.folder / "a.png").read_bytes() == b"rot"
    assert shelf.contents(shelf.past("a.png").earlier) == [b"main", b"eins"]
    # Wieder wie am Anfang: Auch die alte Fassung sieht jetzt aus wie heute.
    shelf.repo.commit("a.png", b"eins", 4)
    assert shelf.contents(shelf.past("a.png").earlier) == [b"main", b"rot"]


def test_after_a_merge_a_sprite_is_compared_as_a_whole(shelf: Shelf) -> None:
    names = [f"{ROVER}/rover{name}" for name in (".json", "_color.png", "_shadow.png")]
    for path in names:
        put(shelf.repo.folder, path, data=path.encode())
    shelf.repo.commit(names[0], b"{}", 0)
    shelf.branch("rot", names[1], b"rot", 1)
    shelf.repo.commit(names[2], b"main", 2)
    shelf.repo.git("merge", "--quiet", "-m", "beides", "rot", minute=3)
    # So wie jetzt, mit beiden Änderungen, sah es in keinem der Commits davor aus.
    titles = [each.made.title for each in shelf.past(*names).earlier]
    assert titles == [f"{names[2]} 2", f"{names[1]} 1", f"{names[0]} 0"]


class Asked:
    """Zählt, was Git gefragt wird, und kann ein Zeitlimit überschreiten."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.questions: list[str] = []
        self.slow = ""
        real = git_versions.run_git

        def run(folder: Path, *arguments: str, **more: Any) -> bytes:
            question = next(each for each in arguments if not each.startswith("-"))
            self.questions.append(question)
            if question == self.slow:
                raise GitError(sentence("git.slow", seconds=8))
            return real(folder, *arguments, **more)

        monkeypatch.setattr(git_versions, "run_git", run)


def test_a_branch_is_compared_only_once(shelf: Shelf, monkeypatch: pytest.MonkeyPatch) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.repo.commit("b.png", b"b", 1)
    shelf.branch("nur-code", "main.py", b"x = 1", 2)
    shelf.repo.git("branch", "derselbe-stand", "nur-code")
    shelf.branch("rot", "a.png", b"rot", 3)
    shelf.repo.git("switch", "--quiet", "--orphan", "fremd")
    shelf.repo.commit("a.png", b"fremd", 4)
    shelf.repo.git("switch", "--quiet", "main")
    asked = Asked(monkeypatch)
    assert [each.branch for each in shelf.past("a.png").branches] == ["rot"]
    assert asked.questions.count("diff") == 3
    assert shelf.past("b.png").branches == ()
    assert [each.branch for each in shelf.past("a.png").branches] == ["rot"]
    assert asked.questions.count("diff") == 3
    # Ein neuer Commit hier ist ein neuer Vergleich.
    shelf.repo.commit("b.png", b"b2", 5)
    shelf.past("a.png")
    assert asked.questions.count("diff") == 6


def test_a_slow_answer_is_not_taken_for_no_difference(
    shelf: Shelf, monkeypatch: pytest.MonkeyPatch
) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.branch("rot", "a.png", b"rot", 1)
    asked = Asked(monkeypatch)
    asked.slow = "diff"
    assert shelf.past("a.png") == Past()
    asked.slow = ""
    assert [each.branch for each in shelf.past("a.png").branches] == ["rot"]


def test_two_questions_at_once_while_a_commit_arrives(
    shelf: Shelf, monkeypatch: pytest.MonkeyPatch
) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    shelf.branch("rot", "a.png", b"rot", 1)
    shelf.branch("blau", "a.png", b"blau", 2)
    real = git_versions.run_git
    waiting = True

    def run(folder: Path, *arguments: str, **more: Any) -> bytes:
        nonlocal waiting
        if waiting and "log" in arguments and any(".." in each for each in arguments):
            # Die erste Frage hat verglichen. Jetzt überholt sie eine zweite, nach einem Commit.
            waiting = False
            shelf.repo.commit("b.png", b"b", 3)
            assert len(shelf.past("a.png").branches) == 2
        return real(folder, *arguments, **more)

    monkeypatch.setattr(git_versions, "run_git", run)
    assert len(shelf.past("a.png").branches) == 2


def test_who_made_it_shows_in_the_docs_of_the_commit(shelf: Shelf) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    for minute, data in ((1, b"zwei"), (2, b"drei")):
        put(shelf.repo.folder, "docs/grafik/UEBERGABE.md", data=data)
        shelf.repo.commit("a.png", data, minute)
    second, first = shelf.past("a.png").earlier
    assert (second.made.docs, first.made.docs) == (("grafik/UEBERGABE.md",), ())


def test_a_sprite_changes_with_any_of_its_files_and_moves_as_a_whole(shelf: Shelf) -> None:
    old = "assets/panzer"
    put(shelf.repo.folder, f"{old}/panzer_shadow.png", data=picture(30, 30))
    put(shelf.repo.folder, f"{old}/panzer.json", data=json.dumps({"sheets": {}}).encode())
    shelf.repo.commit(f"{old}/panzer_color.png", picture(30, 30), 0)
    shelf.repo.commit(f"{old}/panzer_color.png", picture(30, 31), 1)
    (shelf.repo.folder / ROVER).mkdir(parents=True)
    for name in ("_color.png", "_shadow.png", ".json"):
        shelf.repo.git("mv", f"{old}/panzer{name}", f"{ROVER}/rover{name}")
    shelf.repo.git("commit", "--quiet", "-m", "umgezogen", minute=2)
    shelf.repo.commit(f"{ROVER}/rover_shadow.png", picture(30, 33), 3)
    names = [f"{ROVER}/rover{name}" for name in (".json", "_color.png", "_shadow.png")]
    shelf.branch("rot", f"{ROVER}/rover_color.png", picture(30, 34), 4)
    past = shelf.past(*names)
    assert [(each.made.title, each.path) for each in past.earlier] == [
        (f"{old}/panzer_color.png 1", f"{old}/panzer.json"),
        (f"{old}/panzer_color.png 0", f"{old}/panzer.json"),
    ]
    [newer] = past.branches
    assert (newer.branch, newer.path) == ("rot", names[0])
    beside = shelf.versions.beside(past.earlier[0].commit, old)
    assert [each.name for each in beside] == [
        "panzer.json",
        "panzer_color.png",
        "panzer_shadow.png",
    ]
    texts = shelf.versions.texts(past.earlier[0].commit, beside)
    assert texts[f"{old}/panzer.json"] == b'{"sheets": {}}'
    assert texts[f"{old}/panzer_shadow.png"] == picture(30, 30)


def test_a_sprite_without_a_commit(shelf: Shelf) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    assert shelf.past(f"{ROVER}/rover.json", f"{ROVER}/rover_color.png") == Past()


def test_names_when_a_sprite_moves() -> None:
    before, after = "alt/panzer.json", "neu/rover.json"
    assert renamed("neu/rover_walk.png", before, after) == "alt/panzer_walk.png"
    assert renamed("neu/walk.png", before, after) == "alt/walk.png"
    assert renamed("neu/Rover_walk.png", after, after) == "neu/Rover_walk.png"


def test_without_git_there_is_no_past(own_settings: Path) -> None:
    outside = GitVersions(own_settings, own_settings / "frueher")
    assert outside.past(file("a.png"), [file("a.png")]) == Past()
    assert outside.past(file("D:/Filme/a.mp4"), [file("D:/Filme/a.mp4")]) == Past()
    for lost in (
        lambda: outside.beside("0" * 40, "art"),
        lambda: outside.texts("0" * 40, [file("a.json")]),
        lambda: outside.open("0" * 40, "a.png"),
    ):
        with pytest.raises(GoneError):
            lost()
    nobody = NoVersions()
    assert (nobody.past(file("a.png"), ()), nobody.beside("", ""), nobody.texts("", ())) == (
        Past(),
        (),
        {},
    )
    with pytest.raises(GoneError):
        nobody.open("", "a.png")


def test_git_does_not_answer(shelf: Shelf, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*_: object, **__: object) -> bytes:
        raise GitError(sentence("git.slow", seconds=8))

    monkeypatch.setattr(git_versions, "run_git", slow)
    with pytest.raises(UnreadableError):
        shelf.past("a.png")


def test_a_link_is_no_file(shelf: Shelf) -> None:
    try:
        (shelf.repo.folder / "a.png").symlink_to("b.png")
    except OSError:
        pytest.skip("Verknüpfungen darf unter Windows nicht jeder anlegen.")
    shelf.repo.commit("b.png", b"b", 0)
    assert [each.path for each in shelf.versions.beside(shelf.repo.head(), "")] == ["b.png"]
    with pytest.raises(GoneError):
        shelf.versions.open(shelf.repo.head(), "a.png")


def test_old_versions_lie_only_in_the_cache_and_make_room(
    shelf: Shelf, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(git_versions, "LARGEST_CACHE", 25)
    monkeypatch.setattr(git_versions, "LARGEST", 12)
    for minute in range(4):
        shelf.repo.commit("a.png", bytes([minute]) * 10, minute)
    before = sorted(path for path in shelf.repo.folder.rglob("*") if path.is_file())
    newest, middle, oldest = shelf.past("a.png").earlier
    for version, at in ((oldest, 100), (middle, 200)):
        shelf.content(version)
        [fresh] = [path for path in shelf.cache.iterdir() if path.stat().st_mtime > 1000]
        os.utime(fresh, (at, at))
    shelf.content(newest)
    kept = {path.read_bytes()[0] for path in shelf.cache.iterdir()}
    assert kept == {1, 2}
    assert sorted(path for path in shelf.repo.folder.rglob("*") if path.is_file()) == before
    # Noch einmal kostet es Git nicht.
    monkeypatch.setattr(git_versions, "write_git", None)
    assert shelf.content(newest) == bytes([2]) * 10
    shelf.repo.commit("b.png", b"x" * 13, 5)
    with pytest.raises(GoneError):
        shelf.versions.open(shelf.repo.head(), "b.png")


def test_the_cache_cannot_be_written(shelf: Shelf) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    put(shelf.cache.parent, shelf.cache.name)  # Hier lässt sich kein Ordner anlegen.
    with pytest.raises(GoneError):
        shelf.versions.open(shelf.repo.head(), "a.png")


def test_files_know_no_time(shelf: Shelf) -> None:
    shelf.repo.commit("a.png", b"eins", 0)
    assert shelf.versions.beside(shelf.repo.head(), "") == (File("a.png", 4, 0),)
