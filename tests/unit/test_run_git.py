"""Jeder Aufruf von Git: nur lesend, ohne Sperre, und er endet immer."""

import contextlib
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from officorama.shared.git import run_git
from officorama.shared.git_command import GitError, NoRepositoryError
from tests.unit.repo import Repo

NEVER_ENDING = """
import pathlib, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
pathlib.Path(sys.argv[2], "kind").write_text(str(child.pid))
time.sleep(60)
"""


@pytest.fixture
def repo(own_settings: Path) -> Repo:
    repo = Repo(own_settings / "Hafen")
    repo.commit("kran.gd", "1", 0)
    return repo


def test_git_answers_from_the_folder_we_ask_for(repo: Repo) -> None:
    assert run_git(repo.folder, "log", "--format=%s", patience=9) == b"kran.gd 0\n"
    asked = run_git(
        repo.folder, "cat-file", "--batch-check=%(objecttype)", patience=9, given=b"HEAD\n"
    )
    assert asked == b"commit\n"


def test_nothing_found_is_not_an_error(repo: Repo) -> None:
    question = ("config", "--get", "gibt.esnicht")
    assert run_git(repo.folder, *question, patience=9, nothing=1) == b""
    with pytest.raises(GitError, match="Git meldet: "):
        run_git(repo.folder, *question, patience=9)


def test_only_the_first_line_of_a_complaint_is_told(repo: Repo) -> None:
    with pytest.raises(GitError) as failed:
        run_git(repo.folder, "log", "gibt-es-nicht", patience=9)
    assert str(failed.value).startswith("Git meldet: fatal: ambiguous argument 'gibt-es-nicht'")
    assert "\n" not in str(failed.value)


def test_a_folder_without_git_is_something_else_than_a_broken_one(
    repo: Repo, own_settings: Path
) -> None:
    with pytest.raises(NoRepositoryError, match="der Ordner hat kein Git"):
        run_git(own_settings, "status", patience=9)
    broken = own_settings / "Kaputt"
    broken.mkdir()
    (broken / ".git").write_text(f"gitdir: {repo.folder / 'weg'}\n", encoding="utf-8")
    with pytest.raises(GitError, match="Git meldet: ") as failed:
        run_git(broken, "status", patience=9)
    assert not isinstance(failed.value, NoRepositoryError)


def test_a_folder_that_belongs_to_somebody_else_names_the_way_out(repo: Repo) -> None:
    """So ist es oft auf Netzlaufwerken und Festplatten aus einem anderen PC."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
        with pytest.raises(GitError, match=r"vertraut diesem Ordner nicht.*„git status“"):
            run_git(repo.folder, "status", patience=9)


def test_a_hook_that_starts_the_office_does_not_mislead_us(
    repo: Repo, own_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = Repo(own_settings / "Verein")
    other.commit("start.html", "1", 0)
    monkeypatch.setenv("GIT_DIR", str(other.folder / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other.folder))
    assert run_git(repo.folder, "log", "--format=%s", patience=9) == b"kran.gd 0\n"


def test_reading_works_beside_a_lock_and_takes_none(repo: Repo) -> None:
    index = repo.folder / ".git" / "index"
    before = index.read_bytes()
    # Gleicher Inhalt, neue Zeit: Ein gewöhnliches `git status` schriebe jetzt den Index neu.
    (repo.folder / "kran.gd").touch()
    (repo.folder / ".git" / "index.lock").touch()
    assert run_git(repo.folder, "status", "--porcelain", patience=9) == b""
    assert index.read_bytes() == before


def test_without_git_or_folder_it_says_so(
    own_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("officorama.shared.git_command._COMMAND", ("gibt-es-nicht-4711",))
    with pytest.raises(GitError, match="Git ist nicht installiert oder der Ordner fehlt"):
        run_git(own_settings, "status", patience=9)


def test_a_git_that_never_answers_is_stopped_with_its_children(
    own_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "officorama.shared.git_command._COMMAND", (sys.executable, "-c", NEVER_ENDING)
    )
    begin = time.monotonic()
    with pytest.raises(GitError, match="Git antwortet nach 3 Sekunden nicht"):
        run_git(own_settings, "status", patience=3)
    assert time.monotonic() - begin < 5
    child = int((own_settings / "kind").read_text())
    with contextlib.suppress(psutil.NoSuchProcess):
        psutil.Process(child).wait(5)


def test_no_window_flashes_up_and_git_stays_offline(
    own_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def popen(command: list[str], **options: object) -> None:
        calls.append((command, options))
        raise OSError

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr("officorama.shared.git.NO_WINDOW", 0x08000000)
    with pytest.raises(GitError):
        run_git(own_settings, "status", patience=9)
    [(command, options)] = calls
    # Unter Windows steht hier der ganze Pfad zum eigentlichen Git.
    assert Path(command[0]).stem == "git"
    assert command[1:4] == ["--no-optional-locks", "-c", "core.fsmonitor=false"]
    assert options["creationflags"] == 0x08000000
    environment = options["env"]
    assert isinstance(environment, dict)
    assert environment["GIT_NO_LAZY_FETCH"] == "1"


@pytest.mark.parametrize("real", ["ucrt64", "mingw64", None])
def test_windows_gets_git_itself_instead_of_its_starter(
    own_settings: Path, monkeypatch: pytest.MonkeyPatch, real: str | None
) -> None:
    begun: list[str] = []

    def popen(command: list[str], **_: object) -> None:
        begun.append(command[0])
        raise OSError

    def which(_: str) -> str:
        return str(starter)

    starter = own_settings / "Git" / "cmd" / "git.EXE"
    git = own_settings / "Git" / (real or "usr") / "bin" / "git.exe"
    for file in (starter, git):
        file.parent.mkdir(parents=True)
        file.touch()
    monkeypatch.setattr("shutil.which", which)
    monkeypatch.setattr(subprocess, "Popen", popen)
    with pytest.raises(GitError):
        run_git(own_settings, "status", patience=9)
    assert begun == [str(git) if real else "git"]
