"""Die Git-Ansicht der Vorführung: alte Branches aus dem Drehbuch und die von heute."""

from collections.abc import Callable, Collection, Iterable, Mapping
from datetime import datetime, timedelta
from functools import cached_property
from hashlib import sha1
from pathlib import Path
from types import MappingProxyType

from officorama.board.domain.evidence import Evidence, Made
from officorama.board.domain.handing_in import HandedIn
from officorama.buero.adapters.demo_catching_up import CaughtUp
from officorama.buero.adapters.demo_script import (
    ScriptBranch,
    ScriptEarlierCommit,
    ScriptEvidence,
    ScriptInsight,
    ScriptOffice,
)
from officorama.buero.domain.readings import Office
from officorama.buero.ports.branches import GitBook
from officorama.git.domain.branches import (
    BranchState,
    ChangedFile,
    CommitContent,
    FileChange,
    Logged,
    Outcome,
    Overview,
    RepositoryError,
    Trial,
    UnknownCommitError,
)
from officorama.git.domain.drift import Arrival, Drift, Lag, Newest
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.git.domain.repository import Branch, Commit, Repository, Taken
from officorama.shared.language import sentence

MAIN = "main"
MEDIA = Path(__file__).parents[4] / "vorfuehrung" / "medien"


def commit_id(key: str) -> str:
    """Sieht aus wie bei Git und bleibt zur selben Zeit dieselbe."""
    return sha1(key.encode(), usedforsecurity=False).hexdigest()


class DemoRepository:
    """Was in den Worktrees der Personen entstand, steht schon im Stand; der Rest im Drehbuch."""

    def __init__(
        self,
        office: ScriptOffice,
        begin: datetime,
        repository: Repository,
        merged: Mapping[str, Commit] = MappingProxyType({}),
        caught: Mapping[str, CaughtUp] = MappingProxyType({}),
    ) -> None:
        """`merged`: was das Büro heute zusammengeführt hat, je Branch der Commit davon. `caught`:
        welche Branches heute aufholten."""
        self._arrived = {commit.id: name for name, commit in merged.items()}
        office = office.model_copy(
            update={
                "branches": tuple(
                    each.model_copy(
                        update=({"taken": Taken.MERGED} if each.name in merged else {})
                        | ({"conflicts": ()} if each.name in caught else {})
                    )
                    for each in office.branches
                )
            }
        )
        self._office = office
        self._merged = merged
        self._begin = begin
        self._worktrees = [each for each in repository.worktrees if not each.main]
        self._main_folder = next(each for each in repository.worktrees if each.main)
        self._log: dict[str, Logged] = {}
        old = {branch.name: self._old(branch) for branch in office.branches}
        on_main = [each for each in repository.commits if each.worktree is None]
        merges: dict[str, str] = {}
        for branch in office.branches:
            if branch.merged:
                on_main.append(commit := self._earlier(branch.name, branch.merged))
                if branch.taken is Taken.MERGED:  # Sonst per Squash, das sieht man nicht.
                    merges[commit.id] = old[branch.name]
        started = [each for each in on_main if each.at < begin]
        self._base = max(started, key=_at).id
        first = min(started, key=_at).id
        self._tips = old | {
            each.name: self._chain(
                [commit for commit in repository.commits if commit.worktree == each.folder],
                self._base,
            )
            for each in self._worktrees
        }
        for name, commit in merged.items():
            on_main.append(commit)
            merges[commit.id] = self._tips[name]
        self._main = self._chain(on_main, None, merges)
        for branch in office.branches:
            root = self._first(old[branch.name])
            if not branch.unrelated:
                self._log[root] = Logged(self._log[root].commit, (first,))
        for name, each in caught.items():
            if each.main in self._log:  # Sonst war es ein anderer Tag.
                parents = (self._tips[name], each.main)
                self._log[each.commit.id] = Logged(each.commit, parents)
                self._tips[name] = each.commit.id
        self.sign = repr((self._main, self._tips, [each.unpushed for each in repository.worktrees]))

    def branches(self) -> tuple[Branch, ...]:
        mine = [
            Branch(
                each.name,
                tip := self._tips[each.name],
                each.folder,
                taken=Taken.MERGED if tip == self._base or each.name in self._merged else None,
            )
            for each in self._worktrees
        ]
        old = [
            Branch(
                branch.name,
                self._tips[branch.name],
                branch.worktree
                and f"{self._main_folder.folder}\\.claude\\worktrees\\{branch.worktree}",
                branch.lost,
                branch.taken,
            )
            for branch in self._office.branches
        ]
        return tuple(sorted((*mine, *old), key=lambda branch: branch.name or ""))

    def overview(self, count: int) -> Overview:
        log = sorted(self._log.values(), key=lambda each: each.commit.at, reverse=True)
        main = BranchState(
            Branch(MAIN, self._main, self._main_folder.folder),
            self._log[self._main].commit,
            unpushed=self._main_folder.unpushed,
            behind_remote=0,
        )
        return Overview(
            main, tuple(map(self._state, self.branches())), tuple(log[:count]), len(log) > count
        )

    def content(self, commit: str) -> CommitContent:
        logged = self._logged(commit)
        title = logged.commit.title
        insight = self._insight(title)
        if insight is None:
            files = [ChangedFile(f"docs/{path}", 1, 0) for path in logged.commit.docs]
            return CommitContent(logged, title, tuple(files))
        files = [
            ChangedFile(each.path, *(_count(each.hunk, sign) for sign in "+-"))
            for each in insight.changes
        ]
        text = f"{title}\n\n{insight.text}" if insight.text else title
        return CommitContent(logged, text, tuple(files))

    def change(self, commit: str, path: str) -> FileChange:
        title = self._logged(commit).commit.title
        if path not in [file.path for file in self.content(commit).files]:
            raise UnknownCommitError(sentence("git.no_such_change"))
        insight = self._insight(title)
        if insight is None:
            return FileChange(f"@@ -1,0 +1 @@\n+{title}\n")
        return FileChange(next(each.hunk or "" for each in insight.changes if each.path == path))

    def picture(self, commit: str, path: str) -> bytes:
        insight = self._insight(self._logged(commit).commit.title)
        for each in insight.changes if insight else ():
            if each.path == path and each.picture:
                return (MEDIA / each.picture).read_bytes()
        raise UnknownCommitError(sentence("git.no_picture"))

    @property
    def main(self) -> str:
        """Der letzte Commit des Hauptbranches."""
        return self._main

    def drift(self, branches: Collection[str]) -> Drift:
        lags: dict[str, Lag] = {}
        for branch in self.branches():
            if branch.name and branch.name in branches:
                state = self._state(branch)
                lags[branch.name] = state.lag or Lag(state.behind or 0, taken=True)
        return Drift(Newest(MAIN, self._main), lags)

    def arrivals(self, branch: str, since: str | None, until: str) -> tuple[Arrival, ...]:
        """Nur was der Nutzer heute zusammenführen ließ, ändert hier Dateien außer Dokumenten."""
        mine = self._files_of(branch)
        known = self._reached(self._tips[branch]) if branch in self._tips else set[str]()
        known |= self._reached(since) if since in self._log else set[str]()
        found = [
            Arrival(each.id, self._log[each.id].commit.title, files)
            for each in (self._log[one].commit for one in self._reached(until) - known)
            if each.id in self._arrived
            and (files := tuple(sorted(mine & self._files_of(self._arrived[each.id]))))
        ]
        return tuple(sorted(found, key=lambda each: _at(self._log[each.commit].commit)))

    def holds(self, branch: str, commit: str) -> bool:
        return branch in self._tips and commit in self._reached(self._tips[branch])

    def reached(self, tip: Tip) -> Whereabouts:
        """Einen Squash erkennt sie am Drehbuch."""
        branch = next((each for each in self.branches() if each.name == tip.branch), None)
        script = next((each for each in self._office.branches if each.name == tip.branch), None)
        taken = tip.branch in self._merged or (script and script.taken)
        if tip.commit in self._on_main or taken:
            return Whereabouts(Reach.THERE)
        if branch is None:
            return Whereabouts(Reach.NEVER)
        trial = _trial(script)
        clashes = trial.outcome is Outcome.CONFLICT
        return Whereabouts(Reach.CLASHING if clashes else Reach.WAITING, trial.conflicts)

    def _files_of(self, branch: str) -> set[str]:
        """Eines alten Branches oder eines Worktrees, der so heißt."""
        own = (each.files for each in self._office.branches if each.name == branch)
        people = self._office.people.values()
        return {
            file
            for files in (*own, *(each.files for each in people if each.worktree == branch))
            for file in files
        }

    @cached_property
    def _on_main(self) -> set[str]:
        return self._reached(self._main)

    def _state(self, branch: Branch) -> BranchState:
        here = self._reached(branch.tip)
        script = next((each for each in self._office.branches if each.name == branch.name), None)
        place = next((each for each in self._worktrees if each.name == branch.name), None)
        ahead, behind = len(here - self._on_main), len(self._on_main - here)
        trial = None if branch.taken else _trial(script)
        unpushed = place.unpushed if place else script.unpushed if script else 0
        return BranchState(
            branch,
            self._log[branch.tip].commit,
            ahead=ahead,
            behind=behind,
            unpushed=unpushed,
            behind_remote=script.behind_remote if script else (0 if unpushed < ahead else None),
            trial=trial,
            lag=_lag(behind, trial) if trial else None,
        )

    def _old(self, branch: ScriptBranch) -> str:
        return self._chain([self._earlier(branch.name, each) for each in branch.commits], None)

    def _earlier(self, branch: str, row: ScriptEarlierCommit) -> Commit:
        at = self._begin - timedelta(hours=row.hours_ago)
        return Commit(_earlier_id(self._office, branch, row.hours_ago), at, row.title, row.docs)

    def _chain(
        self, commits: Iterable[Commit], base: str | None, merges: dict[str, str] | None = None
    ) -> str:
        """Hängt sie der Reihe nach an `base` und sagt, wo sie enden."""
        tip = base
        for commit in sorted(commits, key=_at):
            parents = (tip, (merges or {}).get(commit.id))
            self._log[commit.id] = Logged(commit, tuple(each for each in parents if each))
            tip = commit.id
        return tip or ""

    def _first(self, commit: str) -> str:
        while parents := self._log[commit].parents:
            commit = parents[0]
        return commit

    def _reached(self, commit: str) -> set[str]:
        found: set[str] = set()
        ahead = [commit]
        while ahead:
            if (each := ahead.pop()) not in found:
                found.add(each)
                ahead += self._log[each].parents
        return found

    def _logged(self, commit: str) -> Logged:
        if commit not in self._log:
            raise UnknownCommitError(sentence("git.no_such_commit"))
        return self._log[commit]

    def _insight(self, title: str) -> ScriptInsight | None:
        return next((each for each in self._office.insights if each.title == title), None)


class DemoBranches(GitBook):
    def __init__(self, repository: Callable[[str], DemoRepository | None]) -> None:
        self._repository = repository

    def overview(self, office: Office, count: int) -> Overview:
        return self._of(office).overview(count)

    def content(self, office: Office, commit: str) -> CommitContent:
        return self._of(office).content(commit)

    def change(self, office: Office, commit: str, path: str) -> FileChange:
        return self._of(office).change(commit, path)

    def picture(self, office: Office, commit: str, path: str) -> bytes:
        return self._of(office).picture(commit, path)

    def drift(self, office: Office, branches: Collection[str]) -> Drift:
        return self._of(office).drift(branches)

    def arrivals(
        self, office: Office, branch: str, since: str | None, until: str
    ) -> tuple[Arrival, ...]:
        return self._of(office).arrivals(branch, since, until)

    def holds(self, office: Office, branch: str, commit: str) -> bool:
        return self._of(office).holds(branch, commit)

    def reached(self, office: Office, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]:
        repository = self._of(office)
        return {tip: repository.reached(tip) for tip in tips}

    def _of(self, office: Office) -> DemoRepository:
        found = self._repository(office.id)
        if found is None:
            raise RepositoryError(sentence("git.no_repository"))
        return found


def handed_in(office: ScriptOffice, branch: str) -> HandedIn:
    """Was jemand laut Drehbuch auf diesem Branch abgab: sein letzter Commit. Auf einem von heute
    ist noch keiner."""
    script = next((each for each in office.branches if each.name == branch), None)
    hours = script.commits[0].hours_ago if script else 0
    trial = _trial(script)
    reach = Reach.CLASHING if trial.outcome is Outcome.CONFLICT else Reach.WAITING
    tip = Tip(_earlier_id(office, branch, hours), branch)
    return HandedIn(tip, Whereabouts(reach, trial.conflicts))


def evidence_of(tip: str, script: ScriptEvidence) -> Evidence:
    """`tip`: der abgegebene Commit, und der ist der neueste."""
    return Evidence(
        proof=script.proof,
        reason=script.reason,
        lacks=script.lacks,
        made=tuple(
            Made(commit_id(f"{tip}-{title}") if at else tip, title)
            for at, title in enumerate(script.commits)
        ),
        commits=len(script.commits),
        files=script.files,
    )


def _earlier_id(office: ScriptOffice, branch: str, hours_ago: float) -> str:
    return commit_id(f"{office.id}-{branch}-{hours_ago}")


def _at(commit: Commit) -> datetime:
    return commit.at


def _lag(behind: int, trial: Trial) -> Lag:
    return Lag(behind, trial.conflicts, unrelated=trial.outcome is Outcome.UNRELATED)


def _trial(script: ScriptBranch | None) -> Trial:
    if script and script.unrelated:
        return Trial(Outcome.UNRELATED)
    if script and script.conflicts:
        return Trial(Outcome.CONFLICT, script.conflicts)
    return Trial(Outcome.CLEAN)


def _count(hunk: str | None, sign: str) -> int | None:
    return None if hunk is None else sum(line.startswith(sign) for line in hunk.splitlines())
