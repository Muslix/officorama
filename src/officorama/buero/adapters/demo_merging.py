"""Zusammenführen in der Vorführung. Hier ändert sich nur das Drehbuch, kein Git."""

import time
from collections.abc import Callable
from datetime import datetime

from officorama.buero.adapters.demo_branches import MAIN, DemoRepository, commit_id
from officorama.buero.domain.readings import Office
from officorama.buero.ports.merging import Merger
from officorama.git.application.merging import Course
from officorama.git.domain.branches import BranchState, Outcome, Overview
from officorama.git.domain.merging import Failure, Landing, Merged, MergeError, Stage, Wanted
from officorama.git.domain.repository import Commit
from officorama.shared.language import Say, sentence

A_STEP = 1.2
"""Sekunden, damit jeder Schritt zu sehen ist."""


class DemoMerger(Merger):
    def __init__(
        self,
        merged: dict[str, dict[str, Commit]],
        repository: Callable[[str], DemoRepository | None],
        now: Callable[[], datetime],
        say: Say,
    ) -> None:
        self._merged = merged
        """Je Büro und Branch der Commit davon. Die Git-Ansicht liest es mit."""
        self._repository = repository
        self._now = now
        self._say = say

    def merge(
        self,
        office: Office,
        wanted: Wanted,
        course: Course,
        landed: Callable[[Landing], None],
        free: Callable[[], bool],
    ) -> Merged:
        """`free` spielt keine Rolle: Das Drehbuch committet im Hauptordner, wann es will."""
        state, last = self._state(office, wanted.branch)
        self._step(course, Stage.FETCHING)
        self._step(course, Stage.JOINING)
        if state.trial and state.trial.outcome is Outcome.CONFLICT:
            why = sentence("merge.conflict")
            others = [f"{last.id[:7]} {last.title}"] if last else []
            raise MergeError(Failure.CONFLICT, why, state.trial.conflicts, commits=others)
        if wanted.check:
            course.hear(self._say(sentence("demo.check_begins")))
            self._step(course, Stage.CHECKING)
            course.hear(self._say(sentence("demo.check_done")))
        self._step(course, Stage.PUSHING)
        commit = Commit(commit_id(f"{office.id}-{wanted.branch}"), self._now(), wanted.message, ())
        self._merged.setdefault(office.id, {})[wanted.branch] = commit
        landing = Landing(wanted.ticket, wanted.branch, commit.id, MAIN)
        landed(landing)
        return Merged(landing, already=False, behind=None, output=course.output)

    def resume(self, office: Office, landed: Callable[[Landing], None]) -> None:
        """Hier endet nie etwas mittendrin."""

    def still_checked(self, office: Office, branch: str, approved: datetime) -> bool | None:
        """Hier zählt nur das Datum: Git gibt es keines."""
        return None

    def _state(self, office: Office, branch: str) -> tuple[BranchState, Commit | None]:
        """Der Branch, und was zuletzt auf den Hauptbranch kam."""
        repository = self._repository(office.id)
        overview = repository.overview(1) if repository else Overview(None)
        for each in overview.branches:
            if each.branch.name == branch:
                return each, overview.main and overview.main.last
        raise MergeError(Failure.OBSTACLE, sentence("merge.no_branch", branch=branch))

    def _step(self, course: Course, stage: Stage) -> None:
        course.enter(stage)
        if stage is Stage.PUSHING:
            time.sleep(A_STEP / 2)
        elif course.stopped.wait(A_STEP):
            course.enter(stage)  # Wirft, denn jemand hat abgebrochen.
