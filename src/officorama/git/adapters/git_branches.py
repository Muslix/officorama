"""Alles für die Git-Ansicht: Branches, Verlauf und was ein Commit ändert (docs/adr/0041).

Das kostet mehr als eine Runde von `GitProject`. Darum läuft es nur, solange jemand hinsieht, und
was Git über zwei Commits sagt, wird gemerkt. Alles nur lesend, und nichts entsteht im Repo.
"""

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from officorama.git.adapters.git_overlaps import STORAGE, merged, tried_merge
from officorama.git.adapters.git_places import (
    HEADS,
    PATIENCE,
    REMOTES,
    Survey,
    below,
    branches_in,
    decoded,
)
from officorama.git.domain.branches import (
    BranchState,
    ChangedFile,
    CommitContent,
    FileChange,
    Logged,
    Outcome,
    Overview,
    Trial,
    UnknownCommitError,
)
from officorama.git.domain.drift import Lag, Newest
from officorama.git.domain.repository import Branch, Commit, Taken
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError
from officorama.shared.language import sentence

MOST_LINES = 1500
MOST_CHARACTERS = 200_000
"""Mehr von einer Änderung liest im Büro niemand."""
NOT_TEXT = "-c", "core.bigFileThreshold=4m"
"""Größere Dateien vergleicht Git nicht Zeile für Zeile, sondern nennt sie nur."""
LARGEST_PICTURE = 30_000_000
LOOKED_BACK = 1000
"""So viele Commits des Hauptbranches sieht es durch, um einen Squash zu erkennen."""
REVERTED = 'Revert "'
"""So beginnt der Titel, wenn `git revert` oder GitHub etwas zurücknimmt, in jeder Sprache."""

_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_NAMES = ("--name-only", "-z", "--no-renames", "--no-relative", "--no-show-signature")
_EXACTLY = ("--raw", "-z", "--no-abbrev", "--no-renames")
_CONTENT = ("-r", "--root", "--no-commit-id", "--no-renames", "--no-relative", "--no-ext-diff")


class Branches:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._lock = Lock()
        """Zwei Fenster dürfen zugleich fragen."""
        self._last: tuple[object, Overview] | None = None
        self._answers: dict[tuple[str, ...], str] = {}
        """Was Git über zwei Commits sagt, gilt für immer. Gemerkt ist, was zuletzt gefragt war."""
        self._before: dict[tuple[str, ...], str] = {}
        self._by_content: frozenset[tuple[str, str]] = frozenset()

    def taken(self, main: str, tip: str) -> Taken | None:
        """Was die letzte Übersicht dazu herausfand. Aus jedem Thread, fragt nichts."""
        return Taken.BY_CONTENT if (main, tip) in self._by_content else None

    def unmerged(self, main: str) -> dict[str, str]:
        """Je Branch, dessen Commits dem Hauptbranch fehlen, sein letzter."""
        listed = self._git(
            *("for-each-ref", "--format=%(refname) %(objectname)"),
            *(f"--no-merged={main}", HEADS),
        )
        return dict(line.split(" ", 1) for line in listed.splitlines())

    def overview(self, found: Survey, count: int) -> Overview:
        with self._lock:
            sign = (found.sign, count)
            if self._last is None or self._last[0] != sign:
                self._before, self._answers = self._answers, {}
                self._last = (sign, self._overview(found, count))
            return self._last[1]

    def content(self, commit: str) -> CommitContent:
        logged, text = self._read(commit)
        listed = self._git(*NOT_TEXT, "diff-tree", *_CONTENT, "--numstat", "-z", *_step(logged))
        return CommitContent(logged, text, tuple(_counted(listed)))

    def change(self, commit: str, path: str) -> FileChange:
        logged, _ = self._read(commit)
        change = self._git(
            *(*NOT_TEXT, "diff-tree", *_CONTENT, "--patch", *_step(logged)),
            *("--", f":(top,literal){path}"),
        )
        if not change:
            raise UnknownCommitError(sentence("git.no_such_change"))
        # Nicht `splitlines`: Das trennt auch an Zeichen, die mitten in einer Zeile stehen dürfen.
        shown = "\n".join(change[:MOST_CHARACTERS].split("\n")[:MOST_LINES])
        return FileChange(shown, cut=len(shown) < len(change))

    def picture(self, commit: str, path: str) -> bytes:
        logged, _ = self._read(commit)
        listed = self._git(
            *("diff-tree", *_CONTENT, *_EXACTLY, *_step(logged), "--", f":(top,literal){path}")
        )
        blob = next((new for name, _, new in _versions(listed) if name == path), "")
        if not blob.strip("0") or int(self._git("cat-file", "-s", blob)) > LARGEST_PICTURE:
            raise UnknownCommitError(sentence("git.no_picture"))
        return run_git(self._folder, "cat-file", "blob", blob, patience=PATIENCE)

    def _overview(self, found: Survey, count: int) -> Overview:
        main, tips = found.main, found.tips
        base = tips[main] if main else None
        trials: dict[str, tuple[Taken | None, Trial | None]] = {}

        def taken(tip: str) -> Taken | None:
            if base is None:  # pragma: no cover (ohne Hauptbranch fragt niemand)
                return None
            trials[tip] = self._tried(base, tip)
            return trials[tip][0]

        branches = branches_in(found, self.unmerged(main) if main else (), taken)
        self._by_content = frozenset(
            (base, branch.tip) for branch in branches if base and branch.taken is Taken.BY_CONTENT
        )
        own = Branch(main.removeprefix(HEADS), tips[main], _seat(found, main)) if main else None
        wanted = [branch.tip for branch in (*branches, *([own] if own else []))]
        last = {each.commit.id: each for each in self._log(wanted, found, "--no-walk")}
        apart = self._all_apart(main) if main else {}
        newest = self._newest(found)

        def state(branch: Branch) -> BranchState:
            ahead, behind = (
                (None, None)
                if base is None or branch is own
                else apart.get(f"{HEADS}{branch.name}") or self._apart(branch.tip, base)
            )
            there = _over_there(found, branch)
            trial = None if branch.taken else trials.get(branch.tip, (None, None))[1]
            lag = None
            if newest and branch.name and branch is not own and not branch.taken:
                if newest.commit == base:
                    lag = _lag_of(behind or 0, trial, found.inner)
                else:
                    lag = self._lag(newest.commit, branch.tip, found.inner)
            return BranchState(
                branch,
                last[branch.tip].commit,
                ahead,
                behind,
                unpushed=self._unpushed(branch.tip, found) if found.remotes else None,
                behind_remote=self._apart(branch.tip, there)[1] if there else None,
                trial=trial,
                lag=lag,
                committed=last[branch.tip].committed,
            )

        log = self._log(
            [*wanted, *(place.head for place in found.places if place.head)],
            found,
            f"--max-count={count + 1}",
        )
        return Overview(
            main=state(own) if own else None,
            branches=tuple(map(state, branches)),
            log=tuple(log[:count]),
            more=len(log) > count,
        )

    def _newest(self, found: Survey) -> Newest | None:
        """`origin/main`, wenn der lokale Hauptbranch nur hinterherhinkt (docs/adr/0066)."""
        if found.main is None:
            return None
        name, here = found.main.removeprefix(HEADS), found.tips[found.main]
        there = found.tips.get(f"{REMOTES}origin/{name}")
        if there and there != here and self._ask("merge-base", here, there).strip() == here:
            return Newest(f"origin/{name}", there)
        return Newest(name, here)

    def _lag(self, main: str, tip: str, inner: str) -> Lag:
        _, behind = self._apart(tip, main)
        if not behind:
            return Lag()
        taken, trial = self._tried(main, tip)
        return replace(_lag_of(behind, trial, inner), taken=taken is not None)

    def _tried(self, main: str, tip: str) -> tuple[Taken | None, Trial | None]:
        """Ob alles schon im Hauptbranch steht, und sonst, wie das Zusammenführen ausginge."""
        fork = self._ask("merge-base", main, tip).strip()
        if fork == tip:
            return Taken.MERGED, None
        if not fork:
            return None, Trial(Outcome.UNRELATED)
        try:
            answer = self._known(
                ("merge-tree", main, tip),
                lambda: tried_merge(self._ask(*STORAGE), main, tip, PATIENCE),
            )
        except GitError:
            return None, Trial(Outcome.UNKNOWN)
        tree, conflicts = merged(answer)
        if tree == self._ask("rev-parse", f"{main}^{{tree}}").strip():
            return Taken.BY_CONTENT, None
        if not conflicts:
            return None, Trial(Outcome.CLEAN)
        if self._was_there(fork, main, tip):
            return Taken.BY_CONTENT, None
        return None, Trial(Outcome.CONFLICT, tuple(sorted(conflicts)))

    def _was_there(self, fork: str, main: str, tip: str) -> bool:
        """Ob jede Datei des Branches im Hauptbranch schon einmal genauso dastand. Dann kam er per
        Squash an, und dort ging es danach weiter: Nur darum stößt er jetzt mit ihm zusammen.

        Nahm der Hauptbranch danach etwas zurück, fehlt es dort vielleicht wieder. Dann nicht.
        """
        mine = {
            path: (old, new)
            for path, old, new in _versions(self._ask("diff-tree", "-r", *_EXACTLY, fork, tip))
        }
        theirs = self._ask(
            *("log", "--no-merges", "--topo-order", f"--max-count={LOOKED_BACK}"),
            *("--format=%x01%s%x00", *_EXACTLY, "--no-relative", "--no-show-signature"),
            f"{fork}..{main}",
        )
        for entry in theirs.split("\x01")[1:]:  # Das Neueste zuerst.
            title, _, changes = entry.partition("\0")
            for path, _, new in _versions(changes):
                if path not in mine:
                    continue
                before, wanted = mine[path]
                if new == wanted:
                    del mine[path]
                elif new == before or title.startswith(REVERTED):
                    return False
        return not mine

    def _all_apart(self, main: str) -> dict[str, tuple[int, int]]:
        """Alle auf einmal kann Git erst ab 2.41. Davor fragt `_apart` jeden einzeln."""
        try:
            listed = self._git("for-each-ref", f"--format=%(refname) %(ahead-behind:{main})", HEADS)
        except GitError:
            return {}
        rows = (line.split(" ") for line in listed.splitlines())
        return {name: (int(ahead), int(behind)) for name, ahead, behind in rows}

    def _apart(self, one: str, other: str) -> tuple[int, int]:
        """Wie viele Commits nur `one` hat und wie viele nur `other`."""
        if one == other:
            return 0, 0
        ahead, behind = self._ask("rev-list", "--left-right", "--count", f"{one}...{other}").split()
        return int(ahead), int(behind)

    def _unpushed(self, tip: str, found: Survey) -> int:
        there = sorted({oid for name, oid in found.tips.items() if name.startswith(REMOTES)})
        if tip in there:
            return 0
        question = ("rev-list", "--count", tip, "--not", "--remotes")
        return int(self._known((*question, *there), lambda: self._git(*question)))

    def _log(self, tips: Iterable[str], found: Survey, *options: str) -> list[Logged]:
        wanted = "".join(f"{tip}\n" for tip in dict.fromkeys(tips))
        if not wanted:
            return []
        written = decoded(
            run_git(
                self._folder,
                *("log", "--stdin", *options, "--format=%x01%H%x00%P%x00%at%x00%ct%x00%s", *_NAMES),
                patience=PATIENCE,
                given=wanted.encode(),
            )
        )
        return [_logged(entry.split("\0"), found.docs) for entry in written.split("\x01")[1:]]

    def _read(self, commit: str) -> tuple[Logged, str]:
        there = _ID.fullmatch(commit) and self._git(
            "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}", nothing=1
        )
        if not there:
            raise UnknownCommitError(sentence("git.no_such_commit"))
        *facts, text = self._git(
            *("log", "--max-count=1", "--no-patch", "--no-show-signature"),
            *("--format=%H%x00%P%x00%at%x00%ct%x00%s%x00%B", commit, "--"),
        ).split("\0", 5)
        return _logged(facts, ""), text.strip()

    def _ask(self, *question: str) -> str:
        return self._known(question, lambda: self._git(*question, nothing=1))

    def _known(self, question: tuple[str, ...], ask: Callable[[], str]) -> str:
        if question not in self._answers:
            known = self._before.get(question)
            self._answers[question] = ask() if known is None else known
        return self._answers[question]

    def _git(self, *arguments: str, nothing: int = 0) -> str:
        return decoded(run_git(self._folder, *arguments, patience=PATIENCE, nothing=nothing))


def _seat(found: Survey, branch: str) -> str | None:
    return next((place.folder for place in found.places if place.branch == branch), None)


def _over_there(found: Survey, branch: Branch) -> str | None:
    """Derselbe Branch auf der Gegenstelle, wie wir ihn zuletzt sahen. Nicht der, dem er folgt: Ein
    Worktree, der von `origin/main` abzweigt, folgt oft dem."""
    names = [
        name
        for name in found.tips
        if branch.name and name.startswith(REMOTES) and name.split("/", 3)[3:] == [branch.name]
    ]
    chosen = f"{REMOTES}origin/{branch.name}"
    return found.tips[chosen if chosen in names else names[0]] if names else None


def _logged(facts: Sequence[str], docs: str) -> Logged:
    commit, parents, at, committed, title, *paths = facts
    changed = below(docs, [path.removeprefix("\n") for path in paths]) if docs else ()
    return Logged(
        Commit(commit, datetime.fromtimestamp(int(at), UTC), title.strip("\n"), changed),
        tuple(parents.split()),
        datetime.fromtimestamp(int(committed), UTC),
    )


def _step(logged: Logged) -> tuple[str, ...]:
    """Was verglichen wird: mit dem ersten Vorgänger, auch bei einer Zusammenführung."""
    return (*logged.parents[:1], logged.commit.id)


def _counted(listed: str) -> Iterator[ChangedFile]:
    for entry in listed.split("\0"):
        if entry:
            added, removed, path = entry.split("\t", 2)
            text = added != "-"
            yield ChangedFile(path, int(added) if text else None, int(removed) if text else None)


def _versions(raw: str) -> Iterator[tuple[str, str, str]]:
    """Je geänderter Datei ihr Name und die Kennungen ihres Inhalts davor und danach, aus
    `--raw -z`. Nur Nullen heißt: Da gibt es sie nicht."""
    parts = iter(raw.split("\0"))
    for facts in parts:
        if facts.strip():
            _, _, old, new, _ = facts.split(" ")
            yield next(parts), old, new


def _lag_of(behind: int, trial: Trial | None, inner: str) -> Lag:
    if trial is None:
        return Lag(behind)
    unrelated = trial.outcome is Outcome.UNRELATED
    return Lag(behind, below(inner, trial.conflicts), unrelated=unrelated)
