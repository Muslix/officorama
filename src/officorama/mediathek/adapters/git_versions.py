"""Frühere Fassungen aus dem Git eines Projekts (docs/adr/0062). Nur lesend: Nichts wird
ausgecheckt, und was alt ist, liegt nur im eigenen Zwischenspeicher."""

import contextlib
import os
import re
import tempfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import BinaryIO

from officorama.mediathek.domain.details import Made
from officorama.mediathek.domain.media import File, Opened, is_absolute, kind_of, suffix_of
from officorama.mediathek.domain.refusals import GoneError, UnreadableError
from officorama.mediathek.domain.versions import (
    Changed,
    Past,
    Step,
    Version,
    committed,
    names_of_old,
    newer_in,
    renamed,
    with_docs,
)
from officorama.mediathek.ports.versions import Versions
from officorama.shared.git import run_git, write_git
from officorama.shared.git_command import GitError, NoRepositoryError

PATIENCE = 8.0
"""Sekunden für eine Frage an Git."""
COPYING = 60.0
"""Sekunden, um eine alte Fassung herauszuholen. Ein Film kann groß sein."""
MOST = 20
"""So viele frühere Fassungen stehen zur Wahl."""
READ = 40
"""So viele Commits liest es dafür: Wer nur etwas umbenennt, ändert keine Fassung."""
MOST_BRANCHES = 50
"""Die neuesten zuerst. Je Branch fragt es Git einmal, danach weiß es das."""
MOST_PATHS = 100
"""Eine Zeile mit allen Dateien wäre Windows zu lang."""
LARGEST = 500_000_000
LARGEST_CACHE = 1_000_000_000
"""Bytes für alle alten Fassungen zusammen."""

_HEADS = "refs/heads/"
_FORMAT = "--format=%x01%H%x00%at%x00%s%x00"
_RAW = ("--raw", "-z", "--no-abbrev", "--relative", "-M")
_STEP = re.compile(
    r":\d+ \d+ (?P<old>\w+) (?P<new>\w+) "
    r"(?:[RC]\d*\0(?P<before>[^\0]+)\0(?P<after>[^\0]+)|[A-Z]\0(?P<path>[^\0]+))"
)
_LISTED = re.compile(r"(\d+) (\w+) (\w+) +(\d+|-)\t(.+)", re.DOTALL)
_PLAIN = frozenset({"100644", "100755"})
"""Eine Verknüpfung wäre hier nur der Pfad, auf den sie zeigt."""


class GitVersions(Versions):
    def __init__(self, folder: Path, cache: Path) -> None:
        self._folder = folder
        self._cache = cache
        self._copying = Lock()
        """Ein Film fragt mehrere Stücke auf einmal an. Herausgeholt wird er trotzdem einmal."""
        self._compared: dict[tuple[str, str], tuple[Step, ...]] = {}
        """Was zwei Commits an Medien unterscheidet, gilt für immer."""
        self._listed: dict[tuple[str, str], tuple[str, int]] = {}
        """Je Commit und Pfad die Kennung des Inhalts und seine Größe."""

    def past(self, anchor: File, files: Sequence[File]) -> Past:
        if is_absolute(anchor.path):
            return Past()
        try:
            head = self._git("rev-parse", "--verify", "--quiet", "HEAD", nothing=1).strip()
            if not head:
                return Past()
            return self._past(head, anchor.path, [file.path for file in files][:MOST_PATHS])
        except NoRepositoryError:
            return Past()
        except GitError as error:
            raise UnreadableError(str(error)) from error

    def beside(self, commit: str, folder: str) -> tuple[File, ...]:
        try:
            return tuple(self._tree(commit, f"{folder}/" if folder else ""))
        except GitError:
            raise GoneError from None

    def texts(self, commit: str, files: Sequence[File]) -> Mapping[str, bytes]:
        try:
            blobs = [self._blob(commit, file.path)[0] for file in files]
            answer = run_git(
                self._folder,
                *("cat-file", "--batch"),
                patience=PATIENCE,
                given="".join(f"{blob}\n" for blob in blobs).encode(),
            )
        except GitError:
            raise GoneError from None
        return dict(zip((file.path for file in files), _contents(answer), strict=True))

    def open(self, commit: str, path: str) -> Opened:
        try:
            blob, size = self._blob(commit, path)
            if size > LARGEST:
                raise GoneError
            return Opened(self._kept(blob), size)
        except GitError, OSError:
            raise GoneError from None

    def _past(self, head: str, anchor: str, paths: Sequence[str]) -> Past:
        history = self._log("--follow", f"--max-count={READ}", "--", anchor)
        whole = history
        if len(paths) > 1:
            names = names_of_old(anchor, history)
            wanted = [renamed(path, name, anchor) for name in names for path in paths]
            options = f"--max-count={READ}", "--", *dict.fromkeys(wanted)
            whole = self._log(*options) if history else []
        changed = self._git(
            *("status", "--porcelain", "-z", "--untracked-files=all", "--no-renames"),
            *("--", *paths),
        )
        versions = list(committed(anchor, history, whole))
        if not changed:
            versions = self._unlike(head, versions, anchor, paths)
        versions = versions[:MOST]
        known = {step.new for commit in whole for step in commit.steps}
        branches = tuple(self._newer(head, anchor, frozenset(paths), known)) if history else ()
        docs = self._docs([version.made.commit for version in (*versions, *branches)])
        return Past(
            tuple(with_docs(each, docs.get(each.made.commit, ())) for each in versions),
            tuple(with_docs(each, docs.get(each.made.commit, ())) for each in branches),
        )

    def _newer(
        self, head: str, anchor: str, paths: frozenset[str], known: set[str]
    ) -> Iterator[Version]:
        listed = self._git(
            *("for-each-ref", "--sort=-committerdate", f"--count={MOST_BRANCHES}"),
            *(f"--no-merged={head}", "--format=%(objectname) %(refname)", _HEADS),
        )
        tips = [(tip, name) for tip, name in (line.split(" ", 1) for line in listed.splitlines())]
        compared = self._differences(head, dict.fromkeys(tip for tip, _ in tips))
        for tip, name in tips:
            steps = [step for step in compared.get((head, tip), ()) if step.before in paths]
            if not any(step.new not in known for step in steps):
                continue
            touched = {path for step in steps for path in (step.before, step.path)}
            last = self._log("--max-count=1", f"{head}..{tip}", "--", *sorted(touched))
            for commit in last:
                branch = name.removeprefix(_HEADS)
                if found := newer_in(branch, tip, commit.made, steps, known, anchor):
                    yield found

    def _unlike(
        self, head: str, versions: Sequence[Version], anchor: str, paths: Sequence[str]
    ) -> list[Version]:
        """Ohne die, die aussehen wie jetzt. Das ist nicht immer die jüngste: Nach einem Merge kann
        der Inhalt aus einem älteren Commit stammen."""
        places = [(head, anchor), *((version.commit, version.path) for version in versions)]
        asked = "".join(
            f"{commit}:./{renamed(path, name, anchor)}\n"
            for commit, name in places
            for path in paths
        )
        answer = run_git(
            self._folder,
            *("cat-file", "--batch-check=%(objectname)"),
            patience=PATIENCE,
            given=asked.encode(),
        )
        # Was es dort nicht gab, nennt Git beim Namen statt mit einer Kennung.
        blobs = [b"" if line.endswith(b" missing") else line for line in answer.splitlines()]
        now, *looks = (blobs[at : at + len(paths)] for at in range(0, len(blobs), len(paths)))
        return [version for version, look in zip(versions, looks, strict=True) if look != now]

    def _differences(
        self, head: str, tips: Iterable[str]
    ) -> Mapping[tuple[str, str], tuple[Step, ...]]:
        """Je Branch, was er änderte. Gefragt wird nur, was noch niemand weiß."""
        known = self._compared
        compared: dict[tuple[str, str], tuple[Step, ...]] = {}
        for tip in tips:
            found = known.get((head, tip))
            if found is None:
                try:
                    found = self._difference(head, tip)
                except GitError:
                    continue  # Es dauert zu lange. Beim nächsten Mal fragt es wieder.
            compared[head, tip] = found
        # Was kein Branch mehr braucht, vergisst es. Wer gerade noch das alte liest, behält es.
        self._compared = compared
        return compared

    def _difference(self, head: str, tip: str) -> tuple[Step, ...]:
        """Seit sie sich trennten, nur Medien und was sie beschreibt. Mit 128 sagt Git, dass sie
        nichts gemeinsam haben."""
        listed = self._git("diff", *_RAW, "--no-ext-diff", f"{head}...{tip}", nothing=128)
        return tuple(
            step for step in _steps(listed) if kind_of(step.path) or suffix_of(step.path) == ".json"
        )

    def _log(self, *arguments: str) -> list[Changed]:
        written = self._git("log", "--no-merges", "--no-show-signature", _FORMAT, *_RAW, *arguments)
        commits: list[Changed] = []
        for entry in written.split("\x01")[1:]:
            commit, at, title, steps = entry.split("\0", 3)
            made = Made(commit, datetime.fromtimestamp(int(at), UTC), title)
            commits.append(Changed(made, tuple(_steps(steps))))
        return commits

    def _docs(self, commits: Sequence[str]) -> dict[str, tuple[str, ...]]:
        """Was sie unter `docs` ändern: Daran erkennt das Büro, von welcher Rolle sie sind."""
        if not commits:
            return {}
        written = self._git(
            *("log", "--no-walk=unsorted", "--format=%x01%H%x00", "--name-only", "-z"),
            *("--relative", "--no-renames", "--no-show-signature", *dict.fromkeys(commits)),
            *("--", "docs"),
        )
        docs: dict[str, tuple[str, ...]] = {}
        for entry in written.split("\x01")[1:]:
            commit, *paths = entry.split("\0")
            changed = (path.removeprefix("\n") for path in paths)
            docs[commit] = tuple(path.removeprefix("docs/") for path in changed if path)
        return docs

    def _tree(self, commit: str, *paths: str) -> Iterator[File]:
        listed = self._git("ls-tree", "-z", "-l", commit, "--", *(path for path in paths if path))
        for entry in listed.split("\0"):
            found = _LISTED.fullmatch(entry)
            if found and found[1] in _PLAIN:
                path, size = found[5], int(found[4])
                self._listed[commit, path] = found[3], size
                yield File(path, size, 0)

    def _blob(self, commit: str, path: str) -> tuple[str, int]:
        if (commit, path) not in self._listed and not list(self._tree(commit, path)):
            raise GoneError
        return self._listed[commit, path]

    def _kept(self, blob: str) -> BinaryIO:
        """Der Inhalt aus dem Zwischenspeicher. Ist er noch nicht dort, schreibt Git ihn hinein."""
        path = self._cache / blob
        with self._copying:
            if not path.is_file():
                self._cache.mkdir(parents=True, exist_ok=True)
                number, name = tempfile.mkstemp(dir=self._cache)
                draft = Path(name)
                try:
                    with os.fdopen(number, "wb") as target:
                        write_git(
                            *(self._folder, "cat-file", "blob", blob),
                            patience=COPYING,
                            target=target,
                        )
                    os.replace(draft, path)
                finally:
                    draft.unlink(missing_ok=True)
                _tidied(self._cache)
            data = path.open("rb")
        with contextlib.suppress(OSError):
            os.utime(path)  # Was lange niemand ansah, geht zuerst.
        return data

    def _git(self, *arguments: str, nothing: int = 0) -> str:
        written = run_git(
            self._folder, "--literal-pathspecs", *arguments, patience=PATIENCE, nothing=nothing
        )
        return written.decode("utf-8", "replace")


def _steps(raw: str) -> Iterator[Step]:
    for found in _STEP.finditer(raw):
        path = found["path"] or found["after"]
        old, new = (each if each.strip("0") else "" for each in (found["old"], found["new"]))
        yield Step(found["before"] or path, path, old, new)


def _contents(answer: bytes) -> Iterator[bytes]:
    """Aus `cat-file --batch`: je Datei eine Zeile mit der Größe, der Inhalt und ein Umbruch."""
    at = 0
    while at < len(answer):
        end = answer.index(b"\n", at)
        size = int(answer[at:end].rsplit(b" ", 1)[1])
        yield answer[end + 1 : end + 1 + size]
        at = end + size + 2


def _tidied(cache: Path) -> None:
    """Wirft weg, was am längsten niemand ansah, bis wieder Platz ist."""
    rows: list[tuple[int, int, Path]] = []
    for path in cache.iterdir():
        with contextlib.suppress(OSError):
            about = path.stat()
            rows.append((about.st_mtime_ns, about.st_size, path))
    rows.sort(reverse=True)
    used = sum(size for _, size, _ in rows)
    while used > LARGEST_CACHE:
        _, size, path = rows.pop()
        used -= size
        with contextlib.suppress(OSError):  # Unter Windows sieht sie vielleicht gerade jemand an.
            path.unlink()
