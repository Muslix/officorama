"""Die Quelle „Git“ am echten PC: Worktrees und Commits jedes Büros."""

from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from officorama.buero.domain.commits import inside
from officorama.buero.domain.readings import (
    Checkout,
    Checkouts,
    Office,
    Offices,
    People,
    Person,
)
from officorama.buero.ports.sources import Reading
from officorama.git.application.following import RepositoryFollower
from officorama.git.domain.branches import CommitContent, FileChange, Overview
from officorama.git.domain.drift import Arrival, Drift
from officorama.git.domain.reach import Tip, Whereabouts
from officorama.git.domain.repository import Repository
from officorama.shared.language import Sentence, sentence, together


class ProjectGit:
    name = "Git"
    interval = 30.0
    """Jede Runde fragt jeden Worktree. Öfter lohnt es nicht: Jeder Aufruf startet ein Programm."""

    def __init__(
        self,
        follow: Callable[[Path], RepositoryFollower],
        offices: Callable[[], Offices],
        people: Callable[[], People],
        now: Callable[[], datetime],
    ) -> None:
        self._follow = follow
        self._offices = offices
        self._people = people
        self._now = now
        self._followers: dict[str, RepositoryFollower] = {}
        """Je Ordner. Ein geschlossenes und wieder eröffnetes Büro beginnt von vorn."""
        self._last: dict[str, Checkout | None] = {}

    def read(self) -> Reading[Checkouts]:
        offices = self._offices()
        self._followers = {
            office.folder: self._followers.get(office.folder) or self._follow(Path(office.folder))
            for office in offices
        }
        midnight = self._now().replace(hour=0, minute=0, second=0, microsecond=0)
        checkouts: dict[str, Checkout | None] = {}
        troubles: list[Sentence] = []
        for office in offices:
            if not office.found:
                continue  # Dass der Ordner fehlt, sagt schon die Quelle „Büros“.
            look = self._followers[office.folder].look(since=midnight - timedelta(days=1))
            if look.trouble:
                troubles.append(
                    sentence("source.of_office", trouble=look.trouble, office=office.name)
                )
            if look.known:
                here = [person for person in self._people() if person.office == office.id]
                checkouts[office.id] = look.repository and Checkout(
                    look.repository, self._makers(self._last.get(office.id), look.repository, here)
                )
        self._last = checkouts
        return Reading(checkouts, hint=together(troubles))

    def latest(self) -> Checkouts:
        """Der zuletzt gelesene Stand. Aus jedem Thread."""
        return self._last

    def overview(self, office: Office, count: int) -> Overview:
        return self._follower(office).overview(count)

    def content(self, office: Office, commit: str) -> CommitContent:
        return self._follower(office).content(commit)

    def change(self, office: Office, commit: str, path: str) -> FileChange:
        return self._follower(office).change(commit, path)

    def picture(self, office: Office, commit: str, path: str) -> bytes:
        return self._follower(office).picture(commit, path)

    def drift(self, office: Office, branches: Collection[str]) -> Drift | None:
        return self._follower(office).drift(branches)

    def arrivals(
        self, office: Office, branch: str, since: str | None, until: str
    ) -> tuple[Arrival, ...]:
        return self._follower(office).arrivals(branch, since, until)

    def holds(self, office: Office, branch: str, commit: str) -> bool:
        return self._follower(office).holds(branch, commit)

    def reached(self, office: Office, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]:
        return self._follower(office).reached(tips)

    def origin(self, office: Office) -> str | None:
        """Siehe `Project.origin`. Wirft `RepositoryError`."""
        return self._follower(office).origin()

    def _follower(self, office: Office) -> RepositoryFollower:
        """Ein eben eröffnetes Büro hat noch keinen."""
        return self._followers.get(office.folder) or self._follow(Path(office.folder))

    def _makers(
        self, last: Checkout | None, repository: Repository, people: Sequence[Person]
    ) -> dict[str, tuple[str, ...]]:
        """Gemerkt, denn wer etwas committet hat, zieht danach oft in einen anderen Worktree um."""
        there = {
            worktree.folder: tuple(
                person.id for person in inside(worktree, repository.worktrees, people)
            )
            for worktree in repository.worktrees
        }
        makers: dict[str, tuple[str, ...]] = {}
        for commit in repository.commits:
            known = last.makers.get(commit.id) if last else None
            # War noch niemand da, sehen wir beim nächsten Mal wieder nach.
            if found := known or there.get(commit.worktree or ""):
                makers[commit.id] = found
        return makers
