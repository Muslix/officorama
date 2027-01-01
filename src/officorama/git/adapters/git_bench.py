"""Führt mit dem Git dieses Rechners zusammen, in einem eigenen Worktree (ADR 0063).

Nur hier und in `git_grounds.py` schreibt das Büro in einem Projekt mit Git. Nie mit `--force`, und
nie an einem Branch, den es dort gibt; einzig den Hauptordner zieht es nach, und nur vorwärts.
"""

import contextlib
import hashlib
import json
import re
import shutil
import time
from collections.abc import Callable, Collection, Generator
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from threading import Event

from officorama.git.adapters.errands import Said, SlowError, StoppedError, ask, shell
from officorama.git.adapters.git_places import (
    HEADS,
    OURS,
    PATIENCE,
    Place,
    Survey,
    decoded,
    survey,
    without_others,
)
from officorama.git.domain.merging import Failure, Landing, Local, MergeError, There
from officorama.git.ports.bench import Bench
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError, git_program, surroundings
from officorama.shared.language import Sentence, sentence

ANSWER = 60.0
"""Sekunden, bis `origin` sagt, wo es steht."""
TRANSFER = 900.0
"""Für alles, was Dateien bewegt. Mit Git LFS sind das leicht einige GB."""
_WRITING = (
    # Pfade im eigenen Ordner können unter Windows länger werden als im Projekt.
    *("-c", "core.longpaths=true"),
    *("-c", "core.fsmonitor=false"),
    # Sonst löste Git einen Konflikt so, wie ihn früher einmal jemand löste.
    *("-c", "rerere.enabled=false"),
    *("-c", "merge.autoStash=false"),
    # Aufräumen soll das Projekt selbst, nicht mitten hierin.
    *("-c", "gc.auto=0"),
    *("-c", "maintenance.auto=false"),
)
_NEVER_ASKS = {
    "LC_ALL": "C",
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "never",
    "GIT_EDITOR": "true",
    "GIT_MERGE_AUTOEDIT": "no",
}
"""Hier sitzt niemand, der ein Kennwort oder eine Nachricht eintippt."""
_REJECTED = re.compile(r"^!\t[^\t]*\t(\[[^\]]*\].*)$", re.MULTILINE)
_WENT_ON = ("fetch first", "non-fast-forward", "stale info", "cannot lock ref")
_PROTECTED = re.compile(
    r"protected branch|repository rule violations|GH006|GH013|through a pull request",
    re.IGNORECASE,
)
SHOWN = 20_000
"""So viele Zeichen vom Ende der Ausgabe zeigt das Büro."""
_ASKED = 50
"""Für so viele Dateien eines Konflikts sucht es die Commits der anderen Seite …"""
_OTHERS = 10
"""… und nennt höchstens so viele, die neuesten zuerst."""
_AGAIN = 5
"""So oft versucht es, seinen Ordner zu löschen. Unter Windows hält ihn oft noch kurz der
Virenschutz."""


class GitBench(Bench):
    def __init__(
        self,
        own: Path,
        copies: Collection[str] = (),
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        self._own = own
        """Außerhalb jedes Projekts."""
        self._copies = copies
        """Was das Büro selbst in den Hauptordner schreibt. Das hält das Nachziehen nicht auf."""
        self._pause = pause

    def local(self, project: Path, branch: str, approved: datetime | None) -> Local:
        with _troubles():
            found = survey(project)
            if "origin" not in _read(project, "remote").split():
                raise _obstacle("merge.no_origin")
            tip = found.tips.get(f"{HEADS}{branch}")
            if tip is None or found.main in (None, f"{HEADS}{branch}"):
                raise _obstacle("merge.no_branch", branch=branch)
            place = next((each for each in found.places if each.branch == HEADS + branch), None)
            return Local(
                main=(found.main or "").removeprefix(HEADS),
                tip=tip,
                changed=len(_changed(place, found)) if place else 0,
                # Mitten in einem Rebase steht der Worktree woanders als der Branch.
                midway=place is not None and (place.head != tip or _is_merging(place)),
                approved=_stood(project, branch, approved) if approved else None,
            )

    def there(self, project: Path, local: Local, branch: str, stopped: Event) -> There:
        main, other = f"{HEADS}{local.main}", f"{HEADS}{branch}"
        said = good(writing(project, ANSWER, stopped, "ls-remote", "origin", main, other))
        tips = dict(line.split("\t", 1)[::-1] for line in said.out.splitlines() if "\t" in line)
        return There(tips.get(main), tips.get(other))

    def fetch(self, project: Path, local: Local, stopped: Event) -> None:
        options = ("--no-tags", "--no-write-fetch-head", "--refmap=", "--no-recurse-submodules")
        wanted = f"{HEADS}{local.main}"
        good(writing(project, TRANSFER, stopped, "fetch", *options, "origin", wanted))

    def arrival(self, project: Path, base: str, commit: str) -> str | None:
        with _troubles():
            if not _is_known(project, commit) or not _contains(project, base, commit):
                return None
            span = f"{commit}..{base}"
            line = _read(project, "rev-list", "--first-parent", span).split()
            since = set(_read(project, "rev-list", "--ancestry-path", span).split())
            with_it = [each for each in line if each in since]
            first = with_it[-1] if with_it else commit
            # Liegt er selbst in der Reihe, brauchte es keinen Commit, um ihn hereinzuholen.
            parent = _read(project, "rev-parse", f"{first}^1").strip() if with_it else commit
            return commit if parent == commit else first

    def carried(self, project: Path, base: str, approved: str, tip: str) -> bool:
        if approved == tip:
            return True
        with _troubles():
            if not _contains(project, tip, approved):
                return False
            own = ("rev-list", "--no-merges", "--max-count=1", tip, "--not", approved, base)
            if _read(project, *own).strip():
                return False
            return _work(project, base, approved) == _work(project, base, tip)

    def stand(self, project: Path, base: str, stopped: Event) -> Path:
        self.tidy(project)
        folder = self._folder(project)
        try:
            folder.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise _trouble("merge.no_place") from None
        add = ("worktree", "add", "--quiet", "--detach", str(folder), base)
        good(writing(project, TRANSFER, stopped, *add))
        return folder

    def join(self, project: Path, base: str, tip: str, message: str, stopped: Event) -> str:
        folder = self.stand(project, base, stopped)
        merge = ("merge", "--quiet", "--no-ff", "--no-edit", "-m", message, tip)
        said = writing(folder, TRANSFER, stopped, *merge)
        if said.code:
            unmerged = ("diff", "--name-only", "--diff-filter=U", "-z")
            files = writing(folder, ANSWER, stopped, *unmerged).out.split("\0")
            if conflicts := [each for each in files if each]:
                # Unter Windows darf ein Befehl nicht beliebig lang werden.
                paths = [f":(top,literal){each}" for each in conflicts[:_ASKED]]
                log = ("log", f"--max-count={_OTHERS}", "--format=%h %s", f"{tip}..{base}")
                others = writing(folder, ANSWER, stopped, *log, "--", *paths).out.splitlines()
                why = sentence("merge.conflict")
                raise MergeError(Failure.CONFLICT, why, conflicts, commits=others)
            good(said)
        return good(writing(folder, ANSWER, stopped, "rev-parse", "HEAD")).out.strip()

    def check(
        self,
        project: Path,
        command: str,
        limit: float,
        stopped: Event,
        hear: Callable[[str], None],
    ) -> str:
        log = self._folder(project).with_suffix(".log")
        with _troubles():
            inner = _read(project, "rev-parse", "--show-prefix").strip()
        place = self._folder(project) / inner
        environment = surroundings()
        try:
            code = shell(
                *(command, place, log, environment, limit, stopped),
                lambda: hear(tail(log)),
            )
        except StoppedError:
            raise _cancelled() from None
        except SlowError:
            why = sentence("merge.check_slow", minutes=round(limit / 60))
            raise MergeError(Failure.SLOW, why, output=tail(log)) from None
        except OSError:
            raise _trouble("merge.no_shell") from None
        if code:
            why = sentence("merge.check_red", code=str(code))
            raise MergeError(Failure.RED, why, output=tail(log))
        return tail(log)

    def push(self, project: Path, landing: Landing) -> bool:
        target = f"{landing.commit}:{HEADS}{landing.main}"
        options = ("push", "--porcelain", "--no-follow-tags", "origin", target)
        said = writing(project, TRANSFER, None, *options)
        if said.code == 0:
            return True
        told = "\n".join((said.out, said.err))
        reason = _REJECTED.search(said.out)
        if reason and any(sign in reason[1] for sign in _WENT_ON):
            return False
        heard = _heard(said.err)
        if _PROTECTED.search(told):
            raise MergeError(Failure.PROTECTED, sentence("merge.protected"), output=heard)
        if reason or "failed to push some refs" in said.err:
            raise MergeError(Failure.REFUSED, sentence("merge.refused"), output=heard)
        raise MergeError(Failure.TROUBLE, sentence("merge.push_unclear"), output=heard)

    def catch_up(
        self, project: Path, landing: Landing, free: Callable[[], bool]
    ) -> Sentence | None:
        name = landing.main
        try:
            found = survey(project)
            home = next((place for place in found.places if place.main), None)
            if home is None or home.branch != HEADS + name:
                return sentence("merge.behind_elsewhere", main=name)
            if _contains(project, home.head or "", landing.commit):
                return None
            if not free():
                return sentence("merge.behind_busy", main=name)
            theirs = {found.inner + path for path in self._copies}
            if set(_changed(home, found)) - theirs or _is_merging(home):
                return sentence("merge.behind_changed", main=name)
            merge = ("merge", "--quiet", "--ff-only", landing.commit)
            said = writing(Path(home.folder), TRANSFER, None, *merge)
        except GitError, MergeError:
            return sentence("merge.behind_trouble", main=name)
        return sentence("merge.behind_apart", main=name) if said.code else None

    def note(self, project: Path, landing: Landing | None) -> None:
        file, before = (folder.with_suffix(".json") for folder in self._folders(project))
        try:
            if landing is None:
                before.unlink(missing_ok=True)  # Zuerst: Sonst gälte nach einem Abbruch er wieder.
                file.unlink(missing_ok=True)
                return
            fresh = file.with_suffix(".neu")
            fresh.write_text(json.dumps(asdict(landing)), encoding="utf-8")
            fresh.replace(file)
        except OSError:
            # Ohne Notiz kein Push. Lässt sie sich nur nicht streichen, liest sie der nächste Klick.
            if landing:
                raise _trouble("merge.no_place") from None

    def noted(self, project: Path) -> Landing | None:
        try:
            raw = json.loads(self._note(project).read_text(encoding="utf-8"))
            return Landing(raw["ticket"], raw["branch"], raw["commit"], raw["main"])
        except OSError, ValueError, KeyError, TypeError:
            return None

    def known_there(self, project: Path, landing: Landing) -> bool:
        with contextlib.suppress(GitError):
            return _contains(project, f"refs/remotes/origin/{landing.main}", landing.commit)
        return False

    def tidy(self, project: Path) -> None:
        folders = self._folders(project)
        for folder in folders:
            self._remove(folder)
            with contextlib.suppress(OSError):
                folder.with_suffix(".log").unlink(missing_ok=True)
        # Den Eintrag im Repo löschen wir selbst: `git worktree prune` nähme auch die Einträge des
        # Teams mit, deren Ordner fehlt.
        with contextlib.suppress(GitError):
            where = ("rev-parse", "--path-format=absolute", "--git-common-dir")
            entries = Path(_read(project, *where).strip()) / "worktrees"
            for folder in folders:
                for entry in entries.glob(f"{folder.name}*"):
                    self._remove(entry)
            with contextlib.suppress(OSError):
                entries.rmdir()  # Nur, wenn er leer ist, genau wie Git.

    def _remove(self, folder: Path) -> None:
        for attempt in range(_AGAIN):
            shutil.rmtree(folder, onexc=writable)
            if not folder.exists():
                return
            self._pause(0.2 * (attempt + 1))

    def _folder(self, project: Path) -> Path:
        """Immer derselbe je Projekt: So findet ihn das Büro auch nach einem Absturz."""
        return self._folders(project)[0]

    def _folders(self, project: Path) -> list[Path]:
        """Den von heute und den von vor der Umbenennung: Dort kann noch etwas liegen."""
        key = hashlib.sha256(str(project).casefold().encode()).hexdigest()[:10]
        return [self._own / f"{name}{key}" for name in OURS]

    def _note(self, project: Path) -> Path:
        file, before = (folder.with_suffix(".json") for folder in self._folders(project))
        return file if file.exists() else before


def writing(folder: Path, patience: float, stopped: Event | None, *arguments: str) -> Said:
    """Ein Aufruf, der etwas ändern darf. Wirft `MergeError`, wenn er nicht zu Ende kommt."""
    command = (git_program(), *_WRITING, "-C", str(folder), *arguments)
    try:
        return ask(command, {**surroundings(), **_NEVER_ASKS}, patience, stopped)
    except StoppedError:
        raise _cancelled() from None
    except SlowError:
        raise _trouble("git.slow", seconds=round(patience)) from None
    except OSError:
        raise _trouble("git.missing") from None


def writable(_function: object, path: str, _error: object) -> None:
    """Git schreibt seine Objekte schreibgeschützt, und Windows löscht so etwas nicht."""
    with contextlib.suppress(OSError):
        Path(path).chmod(0o700)
        Path(path).unlink()


def _read(folder: Path, *arguments: str) -> str:
    return decoded(run_git(folder, *arguments, patience=PATIENCE))


def _stood(folder: Path, branch: str, at: datetime) -> str | None:
    """Wo ein Branch damals endete. Git schreibt mit, wann er sich hier bewegte, auch durch einen
    Commit, der selbst viel älter ist. Gab es ihn hier damals noch nicht, gilt sein Anfang."""
    moment = at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S +0000")
    with contextlib.suppress(GitError):
        return _read(folder, "rev-parse", "--verify", f"{HEADS}{branch}@{{{moment}}}").strip()
    return None


def _is_known(folder: Path, commit: str) -> bool:
    asked = ("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    return bool(run_git(folder, *asked, patience=PATIENCE, nothing=1))


def _contains(folder: Path, base: str, commit: str) -> bool:
    missing = _read(folder, "rev-list", "--max-count=1", commit, "--not", base)
    return not missing.strip()


def _work(folder: Path, base: str, tip: str) -> dict[str, str]:
    """Jede Datei, die der Branch gegenüber dem Hauptbranch ändert, mit Rechten und Inhalt."""
    options = ("--raw", "-z", "--no-renames", "--no-abbrev", "--ignore-submodules=none")
    listed = _read(folder, "diff", *options, f"{base}...{tip}").split("\0")
    # Je Datei ":<Rechte vorher> <nachher> <Inhalt vorher> <nachher> <Zustand>" und der Pfad.
    facts = (line.split(" ") for line in listed[:-1:2])
    return {path: f"{fact[1]} {fact[3]}" for path, fact in zip(listed[1::2], facts, strict=True)}


def _changed(place: Place, found: Survey) -> list[str]:
    options = ("status", "--porcelain", "-z", "--untracked-files=normal", "--no-renames")
    others = without_others(place, found.places)
    listed = _read(Path(place.folder), *options, "--", ":/", *others)
    # Vor jedem Pfad stehen zwei Zeichen für den Zustand und ein Leerzeichen.
    return [entry[3:] for entry in listed.split("\0") if entry]


def _is_merging(place: Place) -> bool:
    where = ("rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD")
    return Path(_read(Path(place.folder), *where).strip()).exists()


def tail(log: Path) -> str:
    """Das Ende. Die Eingabeaufforderung schreibt Umlaute anders als alle anderen."""
    try:
        with log.open("rb") as file:
            size = file.seek(0, 2)
            file.seek(max(0, size - SHOWN))
            raw = file.read()
    except OSError:
        return ""
    if size > SHOWN:
        raw = raw.partition(b"\n")[2] or raw
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp850")
    return text.replace("\r\n", "\n")


def _heard(complaint: str) -> str:
    """Was die Gegenstelle sagte. Der Rest sind Ratschläge für das Terminal, und in einer Adresse
    kann ein Kennwort stehen."""
    lines = [
        line for line in complaint.splitlines() if not line.startswith(("hint:", "To ", "Pushing"))
    ]
    return re.sub(r"(\w+://)[^/@\s]+@", r"\1", "\n".join(lines))[-SHOWN:].strip()


def good(said: Said) -> Said:
    if said.code:
        lines = _heard(said.err).splitlines() or [str(said.code)]
        said_so = next((line for line in lines if line.startswith(("fatal:", "error:"))), lines[0])
        raise _trouble("git.says", said=said_so)
    return said


@contextlib.contextmanager
def _troubles() -> Generator[None]:
    try:
        yield
    except GitError as error:
        why = error.why if isinstance(error.why, Sentence) else sentence("git.says", said=error.why)
        raise MergeError(Failure.TROUBLE, why) from None


def _obstacle(key: str, **values: str | int) -> MergeError:
    return MergeError(Failure.OBSTACLE, sentence(key, **values))


def _trouble(key: str, **values: str | int) -> MergeError:
    return MergeError(Failure.TROUBLE, sentence(key, **values))


def _cancelled() -> MergeError:
    return MergeError(Failure.CANCELLED, sentence("merge.cancelled"))
