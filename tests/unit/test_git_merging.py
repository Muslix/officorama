"""Zusammenführen an echten kleinen Repos mit einer echten Gegenstelle (ADR 0063)."""

import json
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event, Thread, Timer
from typing import Any

import psutil
import pytest

from officorama.git.adapters import git_bench
from officorama.git.adapters.git_bench import GitBench
from officorama.git.adapters.git_places import OURS
from officorama.git.application.merging import Course, Merging
from officorama.git.domain.merging import (
    TRIES,
    Failure,
    Landing,
    Merged,
    MergeError,
    Stage,
    Wanted,
)
from officorama.shared.git_command import GitError
from tests.unit.language import said
from tests.unit.repo import BEGIN
from tests.unit.test_git_branches import TEXT, Harbour, changed

PYTHON = f'"{Path(sys.executable).as_posix()}"'
GREEN = f'{PYTHON} -c "print(1)"'
NOBODY: Callable[[], bool] = lambda: True  # noqa: E731


def git(folder: Path, *arguments: str) -> str:
    command = ["git", "-C", str(folder), *arguments]
    return subprocess.run(command, check=True, capture_output=True).stdout.decode()


class Yard(Harbour):
    """Ein Projekt mit `origin`, darin der gepushte Branch `karte-12-kran`."""

    def __init__(self, folder: Path, main: str = "main") -> None:
        super().__init__(folder)
        self.main = main
        if main != "main":
            self.git("branch", "-m", "main", main)
        self.origin = folder.parent / "gegenstelle.git"
        self.git("init", "--quiet", "--bare", str(self.origin))
        self.git("remote", "add", "origin", str(self.origin))
        self.git("push", "--quiet", "origin", main)
        self.git("switch", "--quiet", "-c", "karte-12-kran")
        self.commit("kran.gd", "Kran\n", 1)
        self.git("push", "--quiet", "origin", "karte-12-kran")
        self.git("switch", "--quiet", main)
        self.own = folder.parent / "eigenes"
        self.bench = GitBench(self.own, pause=lambda _: None)
        self.landed: list[Landing] = []

    def merge(
        self,
        check: str | None = None,
        limit: float = 60,
        course: Course | None = None,
        bench: Any = None,
        free: Callable[[], bool] = NOBODY,
        tip: str | None = None,
        branch: str = "karte-12-kran",
        approved: datetime | None = None,
        blames: bool = False,
    ) -> Merged:
        wanted = Wanted(branch, tip, "Karte 12: Kran", "12", check, limit, approved, blames)
        merging = Merging(bench or self.bench)
        return merging.merge(self.folder, wanted, course or Course(), self.landed.append, free)

    def fails(self, **options: Any) -> MergeError:
        """Danach ist alles, wie es war: hier, bei `origin` und im eigenen Ordner."""
        before = self.picture()
        with pytest.raises(MergeError) as caught:
            self.merge(**options)
        assert self.picture() == before
        assert self.landed == []
        assert self.leftovers() == []
        return caught.value

    def picture(self) -> tuple[str, ...]:
        return (
            git(self.folder, "for-each-ref"),
            git(self.folder, "worktree", "list", "--porcelain"),
            git(self.folder, "status", "--porcelain"),
            git(self.folder, "rev-parse", "HEAD"),
            git(self.origin, "for-each-ref"),
        )

    def leftovers(self) -> list[str]:
        entries = self.folder / ".git" / "worktrees"
        own = [each.name for each in self.own.iterdir()] if self.own.exists() else []
        there = [each.name for each in entries.iterdir()] if entries.exists() else []
        return own + [name for name in there if name.startswith(OURS)]

    def there(self, ref: str = "") -> str:
        return git(self.origin, "rev-parse", ref or self.main).strip()

    def elsewhere(self, path: str = "anderswo.gd", data: str = "1") -> str:
        """Jemand pusht von einem anderen Rechner auf den Hauptbranch."""
        clone = self.folder.parent / "anderer-pc"
        if not clone.exists():
            git(self.folder.parent, "clone", "--quiet", str(self.origin), str(clone))
            for key, value in (("user.name", "Anders"), ("user.email", "a@example.org")):
                git(clone, "config", key, value)
        git(clone, "switch", "--quiet", self.main)
        git(clone, "pull", "--quiet", "--ff-only")
        (clone / path).write_text(data, encoding="utf-8", newline="\n")
        git(clone, "add", "--all")
        git(clone, "commit", "--quiet", "--allow-empty", "-m", f"Von drüben: {path}")
        git(clone, "push", "--quiet", "origin", self.main)
        return git(clone, "rev-parse", "HEAD").strip()

    def hook(self, name: str, script: str, *, there: bool = True) -> None:
        folder = self.origin / "hooks" if there else self.folder / ".git" / "hooks"
        folder.mkdir(exist_ok=True)
        file = folder / name
        file.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8", newline="\n")
        file.chmod(0o755)


@pytest.fixture
def yard(own_settings: Path) -> Yard:
    return Yard(own_settings / "Hafen")


@pytest.mark.parametrize("main", ["main", "master"])
def test_a_smooth_merge_is_checked_pushed_and_pulled_in(own_settings: Path, main: str) -> None:
    yard = Yard(own_settings / "Hafen", main)
    before, tip = yard.there(), yard.there("karte-12-kran")
    look = f"{PYTHON} -c \"print(open('kran.gd').read(), open('kai.gd').read(7))\""
    done = yard.merge(look)
    commit = done.landing.commit
    assert done.landing == Landing("12", "karte-12-kran", commit, main)
    assert (done.already, done.behind, yard.landed) == (False, None, [done.landing])
    assert done.output.splitlines()[0] == "Kran"
    assert yard.there() == commit == yard.head()
    assert git(yard.origin, "rev-parse", f"{commit}^1", f"{commit}^2").split() == [before, tip]
    assert git(yard.origin, "log", "-1", "--format=%s", commit).strip() == "Karte 12: Kran"
    assert yard.there("karte-12-kran") == tip
    assert (yard.folder / "kran.gd").read_text(encoding="utf-8") == "Kran\n"
    assert yard.leftovers() == []


def test_a_second_time_there_is_nothing_left_to_merge(yard: Yard) -> None:
    first = yard.merge()
    again = yard.merge()
    assert (again.already, again.landing) == (True, first.landing)
    assert yard.there() == first.landing.commit


def test_what_someone_else_moved_forward_is_in_its_own_commit(yard: Yard) -> None:
    yard.git("push", "--quiet", "origin", "karte-12-kran:main")
    done = yard.merge()
    assert (done.already, done.landing.commit) == (True, yard.there("karte-12-kran"))
    yard.elsewhere()
    assert yard.merge().landing.commit == done.landing.commit


def test_a_conflict_names_the_files_and_leaves_no_trace(yard: Yard) -> None:
    yard.git("switch", "--quiet", "karte-12-kran")
    yard.commit("hafen.gd", changed(5, "Kran"), 2)
    yard.git("push", "--quiet", "origin", "karte-12-kran")
    yard.git("switch", "--quiet", "main")
    yard.elsewhere("hafen.gd", changed(5, "Anders"))
    # Hat jemand denselben Konflikt schon einmal gelöst, löst Git ihn trotzdem nicht für uns.
    yard.git("config", "rerere.enabled", "true")
    yard.git("config", "rerere.autoupdate", "true")
    error = yard.fails()
    assert (error.failure, error.files) == (Failure.CONFLICT, ("hafen.gd",))
    [other] = error.commits
    assert other.endswith("Von drüben: hafen.gd")


ONLY_WITH_IT = f"{PYTHON} -c \"import os; raise SystemExit(os.path.exists('kran.gd'))\""
ALWAYS_RED = f"{PYTHON} -c \"print('schon lange kaputt'); raise SystemExit(4)\""


def test_a_red_check_is_only_blamed_on_a_branch_if_the_main_branch_was_green(yard: Yard) -> None:
    course = Course()
    error = yard.fails(check=ONLY_WITH_IT, blames=True, course=course)
    assert (error.failure, course.stage) == (Failure.RED, Stage.CHECKING_MAIN)
    error = yard.fails(check=ALWAYS_RED, blames=True)
    assert (error.failure, error.output.strip()) == (Failure.MAIN_RED, "schon lange kaputt")
    assert yard.fails(check=ALWAYS_RED).failure is Failure.RED


def test_while_it_looks_for_who_is_to_blame_it_can_be_cancelled(yard: Yard) -> None:
    course = Course()

    class Cancelled(Meddled):
        def stand(self, project: Path, base: str, stopped: Event) -> Path:
            folder = self._bench.stand(project, base, stopped)
            course.cancel()
            return folder

    bench = Cancelled(yard.bench, lambda: None, 0)
    error = yard.fails(check=ALWAYS_RED, blames=True, course=course, bench=bench)
    assert error.failure is Failure.CANCELLED


def test_just_before_the_push_it_asks_once_more(yard: Yard) -> None:
    error = yard.fails(course=Course(lambda: False))
    assert error.failure is Failure.OBSTACLE
    assert str(error) == "Karte 12 ist noch nicht mit „gut“ geprüft."


def test_a_red_check_stops_it_and_shows_what_it_said(yard: Yard) -> None:
    error = yard.fails(check=f"{PYTHON} -c \"print('Szene kaputt'); raise SystemExit(3)\"")
    assert error.failure is Failure.RED
    assert "(Rückgabewert 3)" in str(error)
    assert error.output.strip() == "Szene kaputt"


def sleeper(yard: Yard) -> str:
    """Startet einen Enkel und wartet."""
    note = (yard.folder.parent / "enkel").as_posix()
    script = yard.folder.parent / "schlaf.py"
    script.write_text(
        "import subprocess, sys, time\n"
        "print('fängt an', flush=True)\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({note!r}, 'w').write(str(child.pid))\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    return f'{PYTHON} "{script.as_posix()}"'


def is_over(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.Error:
        return True


def test_a_check_that_takes_too_long_ends_with_all_it_started(yard: Yard) -> None:
    error = yard.fails(check=sleeper(yard), limit=2)
    assert error.failure is Failure.SLOW
    grandchild = int((yard.folder.parent / "enkel").read_text(encoding="utf-8"))
    assert is_over(grandchild)


def test_what_a_check_leaves_running_ends_with_it(yard: Yard) -> None:
    """Der Befehl ist gleich fertig, und was er startete, hat dann keinen Vorgänger mehr."""
    note = (yard.folder.parent / "enkel").as_posix()
    script = yard.folder.parent / "laesst-zurueck.py"
    script.write_text(
        "import subprocess, sys\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({note!r}, 'w').write(str(child.pid))\n",
        encoding="utf-8",
    )
    yard.merge(f'{PYTHON} "{script.as_posix()}"')
    assert is_over(int(Path(note).read_text(encoding="utf-8")))


def test_until_the_push_it_can_be_cancelled(yard: Yard) -> None:
    course = Course()
    heard: list[str] = []

    def cancel() -> None:
        while "an" not in course.output:
            time.sleep(0.02)
        heard.append(course.output)
        assert course.stage is Stage.CHECKING
        assert course.cancel()

    helper = Thread(target=cancel)
    helper.start()
    error = yard.fails(check=sleeper(yard), course=course)
    helper.join()
    assert error.failure is Failure.CANCELLED
    assert heard[0].startswith("f")


def test_cancelled_before_it_begins(yard: Yard) -> None:
    course = Course()
    course.cancel()
    assert yard.fails(course=course).failure is Failure.CANCELLED


def test_cancelled_while_git_works(yard: Yard) -> None:
    yard.hook("post-checkout", "sleep 30", there=False)
    course = Course()
    timer = Timer(1.5, course.cancel)
    timer.start()
    assert yard.fails(course=course).failure is Failure.CANCELLED
    timer.join()


def test_during_the_push_it_is_too_late(yard: Yard) -> None:
    course = Course()
    course.enter(Stage.PUSHING)
    assert course.cancel() is False
    assert not course.stopped.is_set()


class Meddled:
    """Kurz vor jedem Push geschieht noch etwas."""

    def __init__(self, bench: GitBench, meddle: Callable[[], object], times: int) -> None:
        self._bench = bench
        self._meddle = meddle
        self.left = times

    def __getattr__(self, name: str) -> Any:
        return getattr(self._bench, name)

    def push(self, project: Path, landing: Landing) -> bool:
        if self.left:
            self.left -= 1
            self._meddle()
        return self._bench.push(project, landing)


def test_if_origin_moves_it_begins_again_and_nothing_is_lost(yard: Yard) -> None:
    theirs: list[str] = []
    bench = Meddled(yard.bench, lambda: theirs.append(yard.elsewhere(f"{len(theirs)}.gd")), 2)
    course = Course()
    done = yard.merge(GREEN, bench=bench, course=course)
    assert course.attempt == 3
    assert yard.there() == done.landing.commit
    assert git(yard.origin, "rev-parse", f"{done.landing.commit}^1").strip() == theirs[-1]
    assert git(yard.origin, "rev-list", "--count", f"{theirs[0]}..main").strip() == "3"
    assert yard.leftovers() == []


def test_what_was_not_there_when_it_was_approved_stays_out(yard: Yard) -> None:
    """Auch wenn der Commit selbst älter ist als die Prüfung."""
    approved = BEGIN + timedelta(minutes=30)
    yard.branch("andere", ("anders.gd", "1"), start="karte-12-kran")
    yard.git("branch", "-f", "karte-12-kran", "andere", minute=40)
    yard.git("push", "--quiet", "origin", "karte-12-kran")
    error = yard.fails(approved=approved)
    assert error.failure is Failure.OBSTACLE
    assert str(error) == "In karte-12-kran kam nach dem Prüfen noch etwas dazu."
    assert yard.merge(approved=approved + timedelta(minutes=20)).landing == yard.landed[0]


def brought_in(yard: Yard, **files: str) -> None:
    """Der Baumeister holt den Hauptbranch herein, um 40, und ändert dabei noch `files`."""
    yard.git("fetch", "--quiet", "origin")
    yard.git("switch", "--quiet", "karte-12-kran")
    yard.git("merge", "--quiet", "--no-commit", "--no-ff", "origin/main", minute=40)
    for name, data in files.items():
        (yard.folder / f"{name}.gd").write_text(data, encoding="utf-8", newline="\n")
    yard.git("add", "--all")
    yard.git("commit", "--quiet", "-m", "Hauptbranch hereingeholt", minute=40)
    yard.git("push", "--quiet", "origin", "karte-12-kran")
    yard.git("switch", "--quiet", "main")


@pytest.mark.parametrize(
    ("theirs", "changed_too", "still"),
    [
        ("anderswo.gd", {}, True),
        ("anderswo.gd", {"kran": "Doch anders\n"}, False),
        ("anderswo.gd", {"heimlich": "Noch etwas\n"}, False),
    ],
)
def test_a_good_stays_good_if_only_the_main_branch_came_in(
    yard: Yard, theirs: str, changed_too: dict[str, str], still: bool
) -> None:
    approved = BEGIN + timedelta(minutes=30)
    merging = Merging(yard.bench)
    assert merging.still_checked(yard.folder, "karte-12-kran", approved) is True
    yard.elsewhere(theirs)
    brought_in(yard, **changed_too)
    assert merging.still_checked(yard.folder, "karte-12-kran", approved) is still
    if still:
        assert not yard.merge(approved=approved).already
    else:
        assert yard.fails(approved=approved).failure is Failure.OBSTACLE


def test_a_good_ends_if_the_main_branch_changed_the_same_file(yard: Yard) -> None:
    """Es stößt nicht zusammen, aber so hat die Datei noch niemand geprüft."""
    yard.git("switch", "--quiet", "karte-12-kran")
    yard.commit("hafen.gd", changed(5, "Kran"), 2)
    yard.git("push", "--quiet", "origin", "karte-12-kran")
    yard.git("switch", "--quiet", "main")
    yard.elsewhere("hafen.gd", changed(35, "Anders"))
    brought_in(yard)
    approved = BEGIN + timedelta(minutes=30)
    assert Merging(yard.bench).still_checked(yard.folder, "karte-12-kran", approved) is False


def test_a_good_ends_if_the_branch_was_written_anew(yard: Yard) -> None:
    yard.git("switch", "--quiet", "karte-12-kran")
    yard.git("commit", "--quiet", "--amend", "-m", "Umgeschrieben", minute=40)
    yard.git("switch", "--quiet", "main")
    approved = BEGIN + timedelta(minutes=30)
    merging = Merging(yard.bench)
    assert merging.still_checked(yard.folder, "karte-12-kran", approved) is False
    assert merging.still_checked(yard.folder, "gibt-es-nicht", approved) is None


def test_where_git_no_longer_knows_how_it_was_the_dates_must_do(yard: Yard) -> None:
    (yard.folder / ".git" / "logs" / "refs" / "heads" / "karte-12-kran").unlink()
    approved = BEGIN + timedelta(minutes=30)
    assert Merging(yard.bench).still_checked(yard.folder, "karte-12-kran", approved) is None
    assert not yard.merge(approved=approved).already


def test_a_note_about_a_commit_git_has_cleared_away_stops_nothing(yard: Yard) -> None:
    """Der Push brach ab, kam nie an, und Git räumte den Commit irgendwann weg."""
    yard.merge()
    yard.landed.clear()
    yard.git("switch", "--quiet", "karte-12-kran")
    yard.commit("kran.gd", "Mehr\n", 2)
    yard.git("push", "--quiet", "origin", "karte-12-kran")
    yard.git("switch", "--quiet", "main")
    yard.bench.note(yard.folder, Landing("12", "karte-12-kran", "f" * 40, "main"))
    done = yard.merge()
    assert (yard.landed, done.already) == ([done.landing], False)
    assert yard.leftovers() == []


def test_after_three_times_it_gives_up(yard: Yard) -> None:
    count = iter(range(9))
    bench = Meddled(yard.bench, lambda: yard.elsewhere(f"{next(count)}.gd"), 9)
    with pytest.raises(MergeError) as caught:
        yard.merge(bench=bench)
    assert (caught.value.failure, bench.left) == (Failure.MOVED, 9 - TRIES)
    assert (yard.landed, yard.leftovers()) == ([], [])


def test_a_push_that_is_rejected_says_what_origin_said(yard: Yard) -> None:
    yard.hook("pre-receive", "echo 'Heute nicht' >&2; exit 1")
    error = yard.fails()
    assert error.failure is Failure.REFUSED
    assert "Heute nicht" in error.output


@pytest.mark.parametrize(
    "words",
    [
        "GH006: Protected branch update failed for refs/heads/main.",
        "GH013: Repository rule violations found for refs/heads/main.",
        "Forgejo: Not allowed to push to protected branch main",
        "GitLab: You are not allowed to push code to protected branches on this project.",
    ],
)
def test_a_protected_branch_wants_a_pull_request(yard: Yard, words: str) -> None:
    yard.hook("pre-receive", f"echo '{words}' >&2; exit 1")
    assert yard.fails().failure is Failure.PROTECTED


def test_a_hook_here_can_say_no_as_well(yard: Yard) -> None:
    yard.hook("pre-push", "echo 'Erst die Tests' >&2; exit 1", there=False)
    error = yard.fails()
    assert (error.failure, error.output.splitlines()[0]) == (Failure.REFUSED, "Erst die Tests")


def test_a_push_that_breaks_off_is_cleared_up_by_the_next_click(yard: Yard) -> None:
    """Er kam an, aber das erfuhr hier niemand."""

    class Broken(Meddled):
        def push(self, project: Path, landing: Landing) -> bool:
            self._bench.push(project, landing)
            git(project, "update-ref", "-d", "refs/remotes/origin/main")
            git(project, "remote", "set-url", "origin", "https://127.0.0.1:1/hafen.git")
            return self._bench.push(project, landing)

    with pytest.raises(MergeError) as caught:
        yard.merge(bench=Broken(yard.bench, lambda: None, 0))
    assert caught.value.failure is Failure.TROUBLE
    assert yard.landed == []
    Merging(yard.bench).resume(yard.folder, yard.landed.append)
    assert yard.landed == []  # Ohne `origin` zu fragen, weiß es noch niemand.
    yard.git("remote", "set-url", "origin", str(yard.origin))
    done = yard.merge()
    assert done.already
    assert yard.landed == [done.landing, done.landing]
    assert yard.there() == done.landing.commit
    assert yard.leftovers() == []


class Crash(BaseException):
    """Der Strom ist weg: Danach räumt niemand mehr auf."""


class Dying:
    def __init__(self, bench: GitBench, step: str, *, after: bool) -> None:
        self._bench = bench
        self._step = step
        self._after = after
        self._dead = False

    def __getattr__(self, name: str) -> Any:
        real = getattr(self._bench, name)

        def call(*arguments: Any) -> Any:
            if self._dead or (name == self._step and not self._after):
                self._dead = True
                raise Crash
            result = real(*arguments)
            if name == self._step:
                self._dead = True
                raise Crash
            return result

        return call


@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize(
    "step", ["local", "there", "fetch", "arrival", "join", "check", "push", "note", "catch_up"]
)
def test_after_a_crash_nothing_is_left_and_it_arrives_exactly_once(
    yard: Yard, step: str, after: bool
) -> None:
    before = yard.there()
    with pytest.raises(Crash):
        yard.merge(GREEN, bench=Dying(yard.bench, step, after=after))
    arrived = yard.there() != before
    assert arrived is ((step, after) in {("push", True), ("catch_up", False), ("catch_up", True)})
    if step == "join" and after:
        assert yard.leftovers() != []
        # Die Git-Ansicht zeigt ihn nie: Er gehört nicht zum Team.
        assert set(yard.states()) == {"karte-12-kran"}
    # Das Programm startet neu.
    Merging(yard.bench).resume(yard.folder, yard.landed.append)
    assert {each.ticket for each in yard.landed} == ({"12"} if arrived else set())
    names = [name for name in yard.leftovers() if not name.endswith(".json")]
    assert names == []
    done = yard.merge(GREEN)
    assert {each.commit for each in yard.landed} == {done.landing.commit}
    assert yard.there() == yard.head() == done.landing.commit
    assert git(yard.origin, "rev-list", "--count", f"{before}..main").strip() == "2"
    assert yard.leftovers() == []


def test_a_crash_while_clearing_away_leaves_only_half(yard: Yard) -> None:
    """Der Ordner ist weg, der Eintrag im Repo noch da."""
    with pytest.raises(Crash):
        yard.merge(GREEN, bench=Dying(yard.bench, "check", after=False))
    [folder] = [each for each in yard.own.iterdir() if each.is_dir()]
    shutil.rmtree(folder)
    lost = yard.worktree("verloren", "-b", "verloren")
    shutil.rmtree(lost.folder)
    Merging(yard.bench).resume(yard.folder, yard.landed.append)
    assert yard.leftovers() == []
    # Einträge des Teams bleiben, auch wenn ihr Ordner fehlt.
    assert "verloren" in git(yard.folder, "worktree", "list")


@pytest.mark.parametrize("step", ["join", "push"])
def test_what_a_version_of_before_left_is_cleared_away(
    yard: Yard, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    """Sie nannte ihren Ordner noch `teambuero-merge-…` (ADR 0085)."""
    with monkeypatch.context() as before:
        before.setattr(git_bench, "OURS", OURS[1:] * 2)
        with pytest.raises(Crash):
            yard.merge(GREEN, bench=Dying(yard.bench, step, after=True))
    left = yard.leftovers()
    assert left
    assert all(name.startswith("teambuero-merge-") for name in left)
    assert set(yard.states()) == {"karte-12-kran"}
    Merging(yard.bench).resume(yard.folder, yard.landed.append)
    # Kam der Push an, sagt es die Notiz von damals.
    assert [each.ticket for each in yard.landed] == (["12"] if step == "push" else [])
    done = yard.merge(GREEN)
    assert {each.commit for each in yard.landed} == {done.landing.commit}
    assert yard.leftovers() == []


def lfs(yard: Yard) -> Path:
    """Git LFS, nachgestellt: Ein Filter macht aus Bildern Zeiger, und vor dem Push lädt ein Hook
    die Bilder hoch. So weit reicht, was wir davon brauchen."""
    store, there = yard.folder.parent / "lfs", yard.folder.parent / "lfs-drueben"
    store.mkdir()
    there.mkdir()
    tool = yard.folder.parent / "lfs.py"
    tool.write_text(
        "import hashlib, pathlib, shutil, sys\n"
        f"store, there = pathlib.Path({str(store)!r}), pathlib.Path({str(there)!r})\n"
        "if sys.argv[1] == 'push':\n"
        "    [shutil.copy(each, there) for each in store.iterdir()]\n"
        "    sys.exit()\n"
        "data = sys.stdin.buffer.read()\n"
        "if sys.argv[1] == 'clean':\n"
        "    key = hashlib.sha256(data).hexdigest()\n"
        "    (store / key).write_bytes(data)\n"
        "    sys.stdout.buffer.write(b'oid ' + key.encode())\n"
        "else:\n"
        "    sys.stdout.buffer.write((store / data[4:].decode()).read_bytes())\n",
        encoding="utf-8",
    )
    command = f'{PYTHON} "{tool.as_posix()}"'
    for kind in ("clean", "smudge"):
        yard.git("config", f"filter.lfs.{kind}", f"{command} {kind}")
    yard.git("config", "filter.lfs.required", "true")
    yard.hook("pre-push", f"cat > /dev/null; {command} push", there=False)
    return there


def test_large_files_travel_as_pointers_and_are_uploaded(yard: Yard) -> None:
    there = lfs(yard)
    yard.git("switch", "--quiet", "karte-12-kran")
    yard.commit(".gitattributes", "*.png filter=lfs -text\n", 2)
    yard.commit("kran.png", b"\0Bild", 3)
    yard.git("push", "--quiet", "origin", "karte-12-kran")
    yard.git("switch", "--quiet", "main")
    shutil.rmtree(there)
    there.mkdir()
    yard.merge(f"{PYTHON} -c \"assert open('kran.png', 'rb').read() == b'\\0Bild'\"")
    pointer = git(yard.origin, "show", "main:kran.png")
    assert pointer.startswith("oid ")
    assert (there / pointer[4:]).read_bytes() == b"\0Bild"
    assert (yard.folder / "kran.png").read_bytes() == b"\0Bild"


def test_what_is_missing_first(yard: Yard) -> None:
    tip = yard.there("karte-12-kran")
    crane = yard.worktree("kran", "karte-12-kran")
    (crane.folder / "neu.gd").write_text("1", encoding="utf-8")
    error = yard.fails()
    assert error.failure is Failure.OBSTACLE
    assert str(error) == "In karte-12-kran ist eine Datei nicht committet."
    crane.commit("neu.gd", "1", 2)
    assert "nach dem Prüfen" in str(yard.fails(tip=tip))
    assert "nicht gepusht" in str(yard.fails())
    crane.git("push", "--quiet", "origin", "karte-12-kran")
    crane.git("checkout", "--quiet", "--detach", "HEAD~1")
    marks = yard.folder / ".git" / "worktrees" / "kran" / "rebase-merge"
    marks.mkdir()
    (marks / "head-name").write_text("refs/heads/karte-12-kran\n", encoding="utf-8")
    assert "Merge oder Rebase" in str(yard.fails())
    assert "gibt es hier nicht mehr" in str(yard.fails(branch="weg"))
    git(yard.origin, "symbolic-ref", "HEAD", "refs/heads/karte-12-kran")
    git(yard.origin, "branch", "-D", "main")
    shutil.rmtree(marks)
    crane.git("switch", "--quiet", "karte-12-kran")
    assert "noch nicht" in str(yard.fails())
    yard.git("remote", "remove", "origin")
    assert "kein origin" in str(yard.fails())


def test_a_merge_under_way_with_nothing_changed_counts(yard: Yard) -> None:
    crane = yard.worktree("kran", "karte-12-kran")
    yard.git("branch", "leer", "karte-12-kran")
    crane.git("switch", "--quiet", "leer")
    crane.git("commit", "--quiet", "--allow-empty", "-m", "leer")
    crane.git("switch", "--quiet", "karte-12-kran")
    crane.git("merge", "--quiet", "--no-ff", "--no-commit", "leer")
    assert "Merge oder Rebase" in str(yard.fails())


def test_the_main_folder_stays_behind_when_it_must(yard: Yard) -> None:
    before = yard.head()
    assert "arbeitet gerade jemand" in said(yard.merge(free=lambda: False).behind)
    (yard.folder / "offen.gd").write_text("1", encoding="utf-8")
    assert "nicht committet" in said(yard.merge().behind)
    assert (yard.head(), (yard.folder / "offen.gd").exists()) == (before, True)
    yard.commit("offen.gd", "1", 9)
    assert "eigene Commits" in said(yard.merge().behind)
    yard.git("switch", "--quiet", "-c", "anderes")
    assert "nicht ausgecheckt" in said(yard.merge().behind)


def test_git_that_does_not_answer_is_no_reason_to_stop(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    landing = Landing("12", "karte-12-kran", yard.head(), "main")

    def silent(*_: object, **__: object) -> bytes:
        raise GitError("still")

    monkeypatch.setattr(git_bench, "run_git", silent)
    monkeypatch.setattr(git_bench, "survey", silent)
    assert "vielleicht" in said(yard.bench.catch_up(yard.folder, landing, NOBODY))
    assert yard.bench.known_there(yard.folder, landing) is False
    with pytest.raises(MergeError, match="Git meldet: still"):
        yard.bench.local(yard.folder, "karte-12-kran", None)


def test_histories_that_have_nothing_in_common_stay_apart(yard: Yard) -> None:
    yard.git("switch", "--quiet", "--orphan", "webseite")
    yard.commit("index.html", "1", 3)
    yard.git("push", "--quiet", "origin", "webseite")
    yard.git("switch", "--quiet", "main")
    error = yard.fails(branch="webseite")
    assert error.failure is Failure.TROUBLE
    assert "refusing to merge unrelated histories" in str(error)


def test_without_a_place_of_its_own_nothing_happens(yard: Yard) -> None:
    yard.own.write_text("im Weg", encoding="utf-8")
    with pytest.raises(MergeError, match="eigenen Ordner"):
        yard.merge()
    with pytest.raises(MergeError, match="eigenen Ordner"):
        yard.bench.note(yard.folder, Landing("12", "a", "b", "main"))
    yard.bench.note(yard.folder, None)


def test_a_note_nobody_can_read_counts_as_none(yard: Yard) -> None:
    landing = Landing("12", "a", "b", "main")
    yard.own.mkdir()
    yard.bench.note(yard.folder, landing)
    assert yard.bench.noted(yard.folder) == landing
    [file] = yard.own.iterdir()
    for broken in ("{", "[]", json.dumps({"ticket": "12"})):
        file.write_text(broken, encoding="utf-8")
        assert yard.bench.noted(yard.folder) is None


def test_programs_that_are_missing(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    local = yard.bench.local(yard.folder, "karte-12-kran", None)
    monkeypatch.setattr(git_bench, "git_program", lambda: "gibt-es-nicht")
    with pytest.raises(MergeError, match="nicht installiert"):
        yard.bench.there(yard.folder, local, "karte-12-kran", Event())
    # Der Ordner, in dem er laufen soll, ist weg.
    yard.own.mkdir()
    with pytest.raises(MergeError, match="nicht starten"):
        yard.bench.check(yard.folder, GREEN, 5, Event(), lambda _: None)


def test_an_origin_that_does_not_answer(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(git_bench, "ANSWER", 0.0)
    assert "antwortet nach 0 Sekunden nicht" in str(yard.fails())


def test_the_end_of_a_long_output_is_enough(
    yard: Yard, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(git_bench, "SHOWN", 20)
    assert yard.merge(f'{PYTHON} -c "[print(i) for i in range(50)]"').output.startswith("4")
    log = tmp_path / "log"
    log.write_bytes("ä".encode("cp850"))
    assert git_bench.tail(log) == "ä"
    log.write_bytes(b"x" * 30)
    assert git_bench.tail(log) == "x" * 20
    assert git_bench.tail(tmp_path / "weg") == ""


def test_a_folder_windows_will_not_let_go_of(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    """Beim nächsten Mal ist er weg."""
    waited: list[float] = []
    bench = GitBench(yard.own, pause=waited.append)
    with pytest.raises(Crash):
        yard.merge(GREEN, bench=Dying(bench, "check", after=False))

    def stays(*_: object, **__: object) -> None:
        """Windows hält ihn noch fest."""

    monkeypatch.setattr(git_bench.shutil, "rmtree", stays)
    bench.tidy(yard.folder)
    assert waited
    assert waited == sorted(waited[:5]) * (len(waited) // 5)
    monkeypatch.undo()
    bench.tidy(yard.folder)
    assert yard.leftovers() == []


def test_write_protected_files_go_as_well(tmp_path: Path) -> None:
    file = tmp_path / "objekt"
    file.write_text("1", encoding="utf-8")
    file.chmod(0o400)
    git_bench.writable(None, str(file), None)
    assert not file.exists()


def test_a_subfolder_can_be_the_project(yard: Yard) -> None:
    yard.git("switch", "--quiet", "karte-12-kran")
    yard.commit("spiel/kran.gd", TEXT, 2)
    yard.git("push", "--quiet", "origin", "karte-12-kran")
    yard.git("switch", "--quiet", "main")
    yard.commit("spiel/kai.gd", TEXT, 3)
    yard.git("push", "--quiet", "origin", "main")
    yard.folder /= "spiel"
    look = f"{PYTHON} -c \"open('kran.gd'); open('kai.gd')\""
    assert yard.merge(look).behind is None
