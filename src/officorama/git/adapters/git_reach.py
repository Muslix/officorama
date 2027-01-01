"""Ob das, was jemand zum Prüfen abgab, schon im Hauptbranch ist (docs/adr/0075)."""

from collections.abc import Collection, Mapping

from officorama.git.adapters.git_branches import Branches
from officorama.git.adapters.git_places import HEADS, REMOTES, Survey, below
from officorama.git.domain.branches import Outcome
from officorama.git.domain.drift import Newest
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.shared.git_command import GitError


class Reaches(Branches):
    """Mit eigenem Gedächtnis, wie `Drifts`."""

    def reached(self, found: Survey, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]:
        """Siehe `Project.reached`."""
        with self._lock:
            self._before, self._answers = self._answers, {}
            return {tip: self._reached(found, tip) for tip in tips}

    def _reached(self, found: Survey, tip: Tip) -> Whereabouts:
        try:
            newest = self._newest(found)
            if newest is None:
                return Whereabouts(Reach.NEVER)
            return self._compared(found, newest, tip)
        except GitError:
            return Whereabouts(Reach.UNKNOWN)  # Die anderen kann es trotzdem wissen.

    def _compared(self, found: Survey, newest: Newest, tip: Tip) -> Whereabouts:
        mains = _mains(found, newest)
        there = bool(self._ask("rev-parse", "--verify", "--quiet", f"{tip.commit}^{{commit}}"))
        if there and self._is_in(mains, tip.commit):
            return Whereabouts(Reach.THERE)
        carrier = self._carrier(found, tip, there=there)
        if carrier is None:
            return Whereabouts(Reach.NEVER)
        # Kam auf dem Branch danach etwas dazu, kommt alles zusammen an oder gar nicht.
        if self._is_in(mains, carrier):
            return Whereabouts(Reach.THERE)
        _, trial = self._tried(newest.commit, carrier)
        if trial is None or trial.outcome is Outcome.UNKNOWN:
            return Whereabouts(Reach.UNKNOWN)
        if trial.outcome is Outcome.UNRELATED:
            return Whereabouts(Reach.NEVER)
        if trial.outcome is Outcome.CONFLICT:
            return Whereabouts(
                Reach.CLASHING, below(found.inner, trial.conflicts) or trial.conflicts
            )
        return Whereabouts()

    def _carrier(self, found: Survey, tip: Tip, *, there: bool) -> str | None:
        """Der letzte Commit dessen, womit er in den Hauptbranch käme: sein Branch, sonst ein
        anderer, der ihn hat. Hat ihn keiner mehr, schrieb jemand den Branch um, und die Arbeit
        steht dort in anderen Commits."""
        names = (f"{HEADS}{tip.branch}", f"{REMOTES}origin/{tip.branch}") if tip.branch else ()
        own = next((found.tips[name] for name in names if name in found.tips), None)
        if not there or (own and self._has(own, tip.commit)):
            return own
        listed = self._git(
            *("for-each-ref", "--count=1", "--format=%(objectname)", f"--contains={tip.commit}"),
            *(HEADS, REMOTES),
        ).strip()
        heads = (place.head for place in found.places if place.head and not place.branch)
        return listed or next((head for head in heads if self._has(head, tip.commit)), own)

    def _has(self, one: str, commit: str) -> bool:
        return self._ask("merge-base", commit, one).strip() == commit

    def _is_in(self, mains: tuple[str, ...], commit: str) -> bool:
        return any(self._tried(main, commit)[0] for main in mains)


def _mains(found: Survey, newest: Newest) -> tuple[str, ...]:
    """Der Hauptbranch hier und der von `origin`: Ein Pull Request kommt zuerst dort an."""
    name = newest.name.removeprefix("origin/")
    tips = (found.tips.get(each) for each in (f"{HEADS}{name}", f"{REMOTES}origin/{name}"))
    return tuple(dict.fromkeys((newest.commit, *(each for each in tips if each))))
