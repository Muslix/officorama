"""Was ein Branch vom Hauptbranch verpasst hat (docs/adr/0066). Alles nur lesend: Den Hauptbranch
holt immer die Sitzung selbst herein."""

from collections.abc import Collection
from pathlib import Path

from officorama.git.adapters.git_branches import Branches
from officorama.git.adapters.git_places import HEADS, PATIENCE, REMOTES, Survey, below, decoded
from officorama.git.domain.drift import Arrival, Drift
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError

_NAMES = ("--name-only", "--no-renames", "--no-relative", "-z")


class Drifts(Branches):
    """Mit eigenem Gedächtnis: Die Git-Ansicht fragt nach anderem und in einem anderen Takt."""

    def drift(self, found: Survey, branches: Collection[str]) -> Drift | None:
        """`None`, wenn es keinen Hauptbranch gibt. Einer von drüben heißt `origin/…`."""
        with self._lock:
            self._before, self._answers = self._answers, {}
            newest = self._newest(found)
            if newest is None:
                return None
            lags = {
                name: self._lag(newest.commit, tip, found.inner)
                for name in branches
                if (tip := found.tips.get(f"{HEADS}{name}", found.tips.get(f"{REMOTES}{name}")))
            }
            return Drift(newest, lags)

    def arrivals(
        self, found: Survey, branch: str, since: str | None, until: str
    ) -> tuple[Arrival, ...]:
        """Siehe `Project.arrivals`."""
        with self._lock:
            tip = found.tips.get(f"{HEADS}{branch}")
            if tip is None:
                return ()
            written = self._ask(
                *("log", "--first-parent", "-m", "--format=%x01%H%x00%s%x00", *_NAMES),
                *("--no-show-signature", until, f"^{tip}"),
                *((f"^{since}",) if since else ()),
                "--",
            )
            entries = [entry.split("\0") for entry in written.split("\x01")[1:]]
            if not entries:
                return ()
            mine = self._own(found, branch, until, tip)
            return tuple(
                Arrival(commit, title, files)
                for commit, title, *paths in entries
                if (files := _shared(found.inner, paths, mine))
            )

    def holds(self, found: Survey, branch: str, commit: str) -> bool:
        """Ob der Branch diesen Commit schon hat."""
        tip = found.tips.get(f"{HEADS}{branch}")
        with self._lock:
            return bool(tip) and self._ask("merge-base", commit, tip).strip() == commit

    def _own(self, found: Survey, branch: str, main: str, tip: str) -> frozenset[str]:
        """Was der Branch ändert und im Hauptbranch noch nicht genauso steht, dazu, was in seinem
        Ordner offen oder neu ist. Kam er per Squash an, ist nur noch das Offene seins."""
        committed = frozenset[str]()
        taken, _ = self._tried(main, tip)
        fork = self._ask("merge-base", main, tip).strip()
        if fork and not taken:
            committed = self._between(fork, tip) & self._between(main, tip)
        folder = next(
            (place.folder for place in found.places if place.branch == f"{HEADS}{branch}"), None
        )
        if folder is None:
            return committed
        opened = run_git(
            Path(folder), "diff", *_NAMES, "--no-ext-diff", "HEAD", "--", patience=PATIENCE
        )
        return committed | _paths(decoded(opened)) | _new_in(Path(folder))

    def _between(self, one: str, other: str) -> frozenset[str]:
        return _paths(self._ask("diff-tree", "-r", *_NAMES, one, other))


def _new_in(folder: Path) -> frozenset[str]:
    """Was dort neu liegt und Git noch nicht kennt: Kommt eine Datei gleichen Namens in den
    Hauptbranch, bricht das Hereinholen daran ab."""
    question = ("ls-files", "--others", "--exclude-standard", "-z")
    try:
        return _paths(decoded(run_git(folder, *question, patience=PATIENCE)))
    except GitError:
        # Sehr viele Dateien, die niemand committet. Daran soll nicht der ganze Hinweis hängen.
        return frozenset()


def _shared(inner: str, paths: list[str], mine: frozenset[str]) -> tuple[str, ...]:
    # Vor dem ersten Pfad steht noch ein Zeilenumbruch.
    return below(inner, sorted(mine.intersection(path.removeprefix("\n") for path in paths)))


def _paths(listed: str) -> frozenset[str]:
    return frozenset(path for path in listed.split("\0") if path)
