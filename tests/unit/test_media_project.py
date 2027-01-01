"""Mediathek: echte Ordner mit echtem Git. Was steht in der Liste, und was kommt heraus?"""

import os
import subprocess
import time
from datetime import timedelta
from io import FileIO
from pathlib import Path
from typing import Any, BinaryIO, cast

import pytest

from officorama.mediathek.adapters import project_media
from officorama.mediathek.adapters.project_media import ProjectMedia
from officorama.mediathek.domain.media import File, Opened
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import FolderRefusedError, GoneError, UnreadableError
from officorama.mediathek.ports.project import Found
from officorama.shared.git_command import GitError
from officorama.shared.language import sentence
from tests.unit.media import picture, project, put, settle, there
from tests.unit.repo import BEGIN, Repo


@pytest.fixture
def repo(own_settings: Path) -> Repo:
    return Repo(own_settings / "Hafen")


def paths(found: Found) -> list[str]:
    return sorted(file.path for file in found.files)


def content(opened: Opened) -> bytes:
    with opened.data as data:
        return data.read()


def test_git_says_what_belongs_to_the_project(repo: Repo) -> None:
    put(repo.folder, "art/fertig.png", "art/roh/1.png", "code.gd", "Käfer/ä b.png", "weg.png")
    put(repo.folder, ".gitignore", data=b"roh/\n")
    repo.git("add", "--all")
    (repo.folder / "weg.png").unlink()
    put(repo.folder, "neu.ogg", ".claude/worktrees/kran/art/fertig.png")
    found = project(repo.folder).find(Order())
    assert paths(found) == ["Käfer/ä b.png", "art/fertig.png", "neu.ogg"]
    assert (found.complete, found.missing) == (True, ())


def test_an_office_in_a_folder_of_the_repo(repo: Repo) -> None:
    repo.commit("spiel/bilder/a.png", b"x", 0)
    repo.commit("oben.png", b"x", 1)
    assert paths(project(repo.folder / "spiel").find(Order())) == ["bilder/a.png"]


def test_a_folder_without_git(tmp_path: Path) -> None:
    put(tmp_path, "a.png", "tief/b.ogg", "text.txt")
    put(tmp_path, ".versteckt/c.png", "node_modules/d.png", ".claude/worktrees/x/e.png")
    media = project(tmp_path)
    assert paths(media.find(Order())) == ["a.png", "tief/b.ogg"]
    assert media.made(media.find(Order()).files) == (None, False)


def test_a_huge_folder_without_git_is_read_only_so_far(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project_media, "MOST_SEEN", 2)
    put(tmp_path, "a.png", "b.png", "c/d.png", "c/e/f.png")
    found = project(tmp_path).find(Order())
    assert (paths(found), found.complete) == (["a.png", "b.png"], False)


def test_the_list_has_an_end(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(project_media, "MOST", 2)
    put(repo.folder, "a.png", "b.png", "c.png")
    found = project(repo.folder).find(Order())
    assert (len(found.files), found.complete) == (2, False)


def test_a_damaged_repo_does_not_show_what_it_ignores(tmp_path: Path) -> None:
    put(tmp_path, "roh.png", ".git")
    with pytest.raises(UnreadableError):
        project(tmp_path).find(Order())


def test_a_folder_that_vanishes_while_reading(tmp_path: Path) -> None:
    assert project(tmp_path / "weg", with_git=False).find(Order()) == Found(folders=(("", 0),))


def test_only_a_json_about_sprites_counts(repo: Repo) -> None:
    put(repo.folder, "units/a/a.png", "units/b/b.png", "units/a/a.json")
    put(repo.folder, "units/b/b.json", data=b'{"cell_size": [1, 2], "sheets": {}}')
    put(repo.folder, "daten/c.json", data=b'{"sheets": {}}')
    media = project(repo.folder)
    for _ in range(2):  # Beim zweiten Mal weiß es das schon.
        [description] = media.find(Order()).descriptions
        assert description.path == "units/b/b.json"


def test_added_folders_inside_and_outside(repo: Repo, own_settings: Path) -> None:
    put(repo.folder, ".gitignore", data=b"roh/\n")
    put(repo.folder, "a.png", "art/roh/b.png")
    outside = own_settings / "Filme"
    put(outside, "tag/c.webm", data=b"film")
    media = project(repo.folder)
    added = [
        media.folder(text) for text in ("art/roh", f' "{outside}" ', str(repo.folder / "art/roh"))
    ]
    assert added == ["art/roh", outside.as_posix(), "art/roh"]
    gone = str(own_settings / "weg")
    order = Order(added=(*added[:2], gone))
    found = media.find(order)
    film = f"{outside.as_posix()}/tag/c.webm"
    assert (paths(found), found.missing) == (sorted([film, "a.png", "art/roh/b.png"]), (gone,))
    [opened] = [media.open(file, order) for file in found.files if file.path == film]
    assert content(opened) == b"film"
    # Von einer Datei außerhalb weiß das Git des Projekts nichts.
    assert media.made([file for file in found.files if file.path == film]) == (None, False)
    for text in (".", gone, "gibt/es/nicht"):
        with pytest.raises(FolderRefusedError):
            media.folder(text)


def test_nobody_waits_for_a_network_drive_that_is_off(
    repo: Repo, own_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dort hält Windows jede Frage bis zu einer Minute auf. Nur `there` hat dafür eine Frist."""
    put(repo.folder, "a.png")
    drive = own_settings / "nas"
    put(drive, "tief/film.webm")
    settle(own_settings)
    order, on = Order(added=(drive.as_posix(),)), True
    stat, realpath, scandir = Path.stat, os.path.realpath, os.scandir

    def answers(path: object) -> None:
        assert on or not Path(str(path)).is_relative_to(drive), path

    def asked_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        answers(path)
        return stat(path, follow_symlinks=follow_symlinks)

    def asked_realpath(path: Path) -> str:
        answers(path)
        return realpath(path)

    def asked_scandir(path: Path) -> object:
        answers(path)
        return scandir(path)

    monkeypatch.setattr(Path, "stat", asked_stat)
    monkeypatch.setattr(os.path, "realpath", asked_realpath)
    monkeypatch.setattr(os, "scandir", asked_scandir)
    media = ProjectMedia(
        repo.folder,
        lambda path: path.open("rb"),
        lambda folders: frozenset(folders) if on else frozenset(),
    )
    before = media.find(order)
    [film] = [file for file in before.files if file.name == "film.webm"]
    assert media.unchanged(before, order)
    on = False
    assert not media.unchanged(before, order)
    with pytest.raises(GoneError):
        media.open(film, order)
    without = media.find(order)
    assert (paths(without), without.missing) == (["a.png"], order.added)
    assert media.unchanged(without, order)
    on = True  # Kommt es wieder, steht auch der Film wieder da.
    assert not media.unchanged(without, order)
    assert media.find(order) == before


def test_credits_count_even_from_a_hidden_group(repo: Repo) -> None:
    put(repo.folder, "assets/titel.png", "assets/CREDITS.md", "assets/units/a.png")
    found = project(repo.folder).find(Order().hide("assets"))
    assert paths(found) == ["assets/units/a.png"]
    assert [file.path for file in found.credits] == ["assets/CREDITS.md"]


def link(at: Path, to: Path) -> None:
    try:
        at.symlink_to(to, target_is_directory=to.is_dir())
    except OSError:  # Unter Windows darf das nicht jeder.
        pytest.skip("Verknüpfungen sind hier nicht erlaubt")


def test_no_link_leads_out_of_the_folder(tmp_path: Path) -> None:
    folder, outside = tmp_path / "Hafen", tmp_path / "privat"
    put(folder, "gut.png", ".env")
    put(outside, "geheim.png")
    link(folder / "raus.png", outside / "geheim.png")
    link(folder / "innen.png", folder / "gut.png")
    link(folder / "env.png", folder / ".env")
    media = project(folder, with_git=False)
    # Beim Suchen ohne Git fallen Verknüpfungen weg, Git dagegen nennt sie.
    assert paths(media.find(Order())) == ["gut.png"]
    for name in ("raus.png", "env.png", "../privat/geheim.png"):
        with pytest.raises(GoneError):
            media.open(File(name, 1, 0), Order())
    assert content(media.open(File("innen.png", 1, 0), Order())) == b"x"


def test_git_knows_links_and_none_that_leads_out_is_listed(repo: Repo, own_settings: Path) -> None:
    put(own_settings / "privat", "geheim.png")
    put(repo.folder, "gut.png")
    link(repo.folder / "raus.png", own_settings / "privat" / "geheim.png")
    link(repo.folder / "innen.png", repo.folder / "gut.png")
    assert paths(project(repo.folder).find(Order())) == ["gut.png", "innen.png"]


def test_a_folder_that_became_a_link_afterwards(repo: Repo, own_settings: Path) -> None:
    repo.commit("bilder/a.png", b"x", 0)
    media = project(repo.folder)
    [known] = media.find(Order()).files
    put(own_settings / "privat", "a.png")
    (repo.folder / "bilder" / "a.png").unlink()
    (repo.folder / "bilder").rmdir()
    link(repo.folder / "bilder", own_settings / "privat")
    with pytest.raises(GoneError):
        media.open(known, Order())
    assert paths(media.find(Order())) == []


def test_a_file_that_is_gone_or_no_file(tmp_path: Path) -> None:
    (tmp_path / "ordner.png").mkdir()
    media = project(tmp_path)
    for name in ("weg.png", "ordner.png"):
        with pytest.raises(GoneError):
            media.open(File(name, 1, 0), Order())


def test_something_that_opens_but_is_no_file(tmp_path: Path) -> None:
    media = project_media.ProjectMedia(
        tmp_path, lambda _: os.fdopen(os.pipe()[0], "rb"), lambda _: frozenset()
    )
    with pytest.raises(GoneError):
        media.open(File("rohr.png", 1, 0), Order())


def test_a_json_that_is_gone_describes_nothing(tmp_path: Path) -> None:
    put(tmp_path, "a.png", "a.json", data=b'{"sheets": {}}')

    def gone(path: Path) -> BinaryIO:
        raise FileNotFoundError(path)

    assert ProjectMedia(tmp_path, gone, there).find(Order()).descriptions == ()


def test_changes_show_without_reading_everything(repo: Repo) -> None:
    put(repo.folder, "bilder/tief/a.png", "code/x.gd")
    settle(repo.folder)
    media = project(repo.folder)
    found = media.find(Order())
    assert media.unchanged(found, Order())
    put(repo.folder, "code/y.gd")  # Hier liegen keine Medien.
    assert media.unchanged(found, Order())
    put(repo.folder, "bilder/tief/a.png", data=b"anders")
    assert not media.unchanged(found, Order())
    found = media.find(Order())
    put(repo.folder, "bilder/neu/b.png")
    assert not media.unchanged(found, Order())


def test_what_appears_while_reading_shows_the_next_time(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(repo.folder, "bilder/a.png")
    settle(repo.folder)
    run_git = project_media.run_git

    def listed(folder: Path, *arguments: str, patience: float) -> bytes:
        """Kaum hat Git alles genannt, kommt noch ein Bild dazu."""
        answer = run_git(folder, *arguments, patience=patience)
        put(repo.folder, "bilder/b.png")
        return answer

    monkeypatch.setattr(project_media, "run_git", listed)
    media = project(repo.folder)
    found = media.find(Order())
    assert paths(found) == ["bilder/a.png"]
    assert not media.unchanged(found, Order())
    found = media.find(Order())
    assert paths(found) == ["bilder/a.png", "bilder/b.png"]
    assert not media.unchanged(found, Order())  # Noch nicht zur Ruhe gekommen.
    settle(repo.folder)
    assert media.unchanged(media.find(Order()), Order())


def test_a_folder_from_the_future_is_not_read_forever(repo: Repo) -> None:
    put(repo.folder, "bilder/a.png")
    settle(repo.folder)
    later = time.time() + 1_000_000
    os.utime(repo.folder / "bilder", (later, later))
    media = project(repo.folder)
    assert media.unchanged(media.find(Order()), Order())


def test_a_json_that_opens_but_cannot_be_read(repo: Repo) -> None:
    """Gesperrt, oder das Laufwerk bricht weg: Der Rest der Liste ist trotzdem da."""
    put(repo.folder, "units/a.png", "units/a.json", data=b'{"sheets": {}}')
    locked = True

    class Broken(FileIO):
        def read(self, size: int | None = -1, /) -> bytes:
            raise PermissionError

    def opening(path: Path) -> BinaryIO:
        return cast("BinaryIO", Broken(path)) if locked else path.open("rb")

    media = ProjectMedia(repo.folder, opening, there)
    found = media.find(Order())
    assert (paths(found), found.descriptions) == (["units/a.png"], ())
    locked = False  # Es hat sich nicht gemerkt, dass es nicht ging.
    [description] = media.find(Order()).descriptions
    assert description.path == "units/a.json"


def test_the_last_commit_of_a_thing(repo: Repo) -> None:
    put(repo.folder, "docs/grafik/UEBERGABE.md")
    repo.commit("a_color.png", b"1", 1)
    repo.commit("a_shadow.png", b"1", 2)
    repo.commit("b.png", b"1", 3)
    media = project(repo.folder)
    files = [file for file in media.find(Order()).files if file.path != "b.png"]
    made, uncommitted = media.made(files)
    assert made is not None
    assert (made.title, made.docs, uncommitted) == ("a_shadow.png 2", (), False)
    assert made.at == BEGIN + timedelta(minutes=2)
    made, _ = media.made([file for file in files if file.path == "a_color.png"])
    assert made is not None
    assert (made.title, made.docs) == ("a_color.png 1", ("grafik/UEBERGABE.md",))
    put(repo.folder, "a_color.png", "neu.png", data=b"22")
    assert media.made(files)[1] is True
    assert media.made([File("neu.png", 2, 0)]) == (None, True)


def test_git_fails_when_asked_for_the_commit(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    put(repo.folder, "a.png")
    media = project(repo.folder)
    files = media.find(Order()).files
    assert media.made(files) == (None, True)  # Noch gar kein Commit.

    def too_slow(*_: object, **__: object) -> bytes:
        raise GitError(sentence("git.slow", seconds=8))

    # Eine Frist von 0 genügt nicht: Unter Last ist Git manchmal schon vor dem Nachsehen fertig.
    monkeypatch.setattr(project_media, "run_git", too_slow)
    assert media.made(files) == (None, False)


@pytest.mark.parametrize("slow", [{"log"}, {"log", "rev-parse"}])
def test_a_changed_file_is_not_new_only_because_git_was_slow(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, slow: set[str]
) -> None:
    repo.commit("a.png", b"1", 1)
    put(repo.folder, "a.png", data=b"22")
    media = project(repo.folder)
    files = media.find(Order()).files
    assert media.made(files)[1] is True
    run_git = project_media.run_git

    def too_slow(folder: Path, *arguments: str, **more: Any) -> bytes:
        if slow.intersection(arguments):
            raise GitError(sentence("git.slow", seconds=8))
        return run_git(folder, *arguments, **more)

    monkeypatch.setattr(project_media, "run_git", too_slow)
    assert media.made(files) == (None, False)


def test_a_project_as_large_as_a_game_lists_in_time(repo: Repo) -> None:
    """Gezählt am 28.12.2026: 936 Bilder, 102 Klänge, 264 Vorschaubögen, zusammen 3.600 Dateien."""
    image = picture()
    for number in range(234):
        folder = f"game/assets/sprites/art{number % 6}/ding{number}"
        layers = ("color", "shadow", "team", "glow")
        put(repo.folder, *(f"{folder}/body_{layer}.png" for layer in layers), data=image)
        put(repo.folder, f"{folder}/ding{number}.json", data=b'{"sheets": {}}')
    put(repo.folder, *(f"game/assets/sounds/k_{number}.ogg" for number in range(102)))
    put(repo.folder, *(f"art/output/d{number}/preview.png" for number in range(264)), data=image)
    put(repo.folder, *(f"game/s{number % 40}/{number}.gd" for number in range(2064)))
    subprocess.run(["git", "-C", str(repo.folder), "add", "--all"], check=True)
    media = project(repo.folder)
    begin = time.monotonic()
    found = media.find(Order())
    assert time.monotonic() - begin < 2
    assert (len(found.files), len(found.descriptions)) == (1302, 234)
