"""Sieht nach, was in den Dateien eines Teams von früher noch steht, damit es aufs Board kommt."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from officorama.team.domain.board import read_board
from officorama.team.domain.founding import folders_of
from officorama.team.domain.meeting import read_checks, read_rounds
from officorama.team.domain.old_handovers import NAME, OldHandover, is_untouched
from officorama.team.domain.procedure import Procedure, read_procedure
from officorama.team.domain.rule_files import LEAD_FILE, PROCEDURE_FILE, TASK_FILE, RuleFile
from officorama.team.domain.tasks import TaskList, read_tasks
from officorama.team.domain.team import Former, Leftover, OldRules, Role, Team
from officorama.team.ports.project import Page, Project, UnreadableError

SELDOM = timedelta(minutes=1)
"""So oft sieht das Büro höchstens nach. Was dort steht, gilt nicht, es wartet nur."""


@dataclass(frozen=True, slots=True)
class Look:
    """Was ein Blick in das Projekt ergeben hat."""

    team: Team
    """Ohne solche Dateien steht nichts darin. Das ist ganz normal."""
    unreadable: tuple[str, ...] = ()
    """Dateien, die da sind, sich aber nicht lesen lassen. Es gilt, was zuletzt darin stand."""
    unread: tuple[str, ...] = ()
    """Abschnitte in `AUFGABEN.md` mit einer gefüllten Tabelle, die niemand hier versteht."""


class _Document[T]:
    """Eine Datei mit dem, was zuletzt darin stand."""

    def __init__(self, name: str, understand: Callable[[Page], T], empty: T) -> None:
        self.name = name
        self.content = empty
        self._understand = understand
        self._empty = empty
        self._page: Page | None = None

    @property
    def known(self) -> bool:
        return self._page is not None

    @property
    def text(self) -> str:
        return self._page.text if self._page else ""

    def look(self, project: Project) -> bool:
        """Ob es die Datei gibt. Zerlegt sie nur, wenn sie sich geändert hat."""
        page = project.page(self.name)
        if page is not self._page:
            self.content = self._understand(page) if page else self._empty
            self._page = page
        return self.known


class TeamFollower:
    """Ein Projekt. Ruft man regelmäßig auf, immer aus demselben Thread."""

    def __init__(
        self,
        project: Project,
        now: Callable[[], datetime],
        crew: Callable[[], Mapping[str, Sequence[str]]] = lambda: {},
    ) -> None:
        """`crew`: je Rolle des Büros, wie sie früher hieß; leer, solange es keine am Board hat."""
        self._crew = crew
        self._project = project
        self._now = now
        self._sheet = _Document(
            TASK_FILE, lambda page: read_tasks(page.text, page.changed), TaskList()
        )
        self._notes = _Document("team/BRETT.md", lambda page: read_board(page.text), ())
        self._lead: _Document[None] = _Document(LEAD_FILE, lambda _: None, None)
        """Nur ihr Text zählt: Darin stehen vielleicht noch Regeln."""
        self._rounds = _Document(
            "team/RUECKBLICK.md", lambda page: read_rounds(page.text, page.changed), ()
        )
        self._checks = _Document("team/PRUEFUNG.md", lambda page: read_checks(page.text), ())
        self._procedure = _Document(
            PROCEDURE_FILE, lambda page: read_procedure(page.text), Procedure()
        )
        self._old: dict[str, _Document[datetime | None]] = {}
        """Je Ordner, denn zwei Rollen können sich einen teilen."""
        self._seen: tuple[datetime, Mapping[str, Sequence[str]], Look] | None = None
        """Wann das zuletzt war, mit welchen Rollen, und was es ergab."""

    def look(self) -> Look:
        """Heißen die Rollen inzwischen anders, liegen alte Übergaben vielleicht woanders."""
        now, crew = self._now(), self._crew()
        if self._seen is None or now - self._seen[0] >= SELDOM or crew != self._seen[1]:
            self._seen = now, crew, self._look(crew)
        return self._seen[2]

    def _look(self, crew: Mapping[str, Sequence[str]]) -> Look:
        unreadable: list[str] = []

        def there(document: _Document[Any]) -> bool:
            """Ob wir etwas aus dieser Datei wissen."""
            try:
                return document.look(self._project)
            except UnreadableError:
                unreadable.append(document.name)
                return document.known

        for file in (
            *(self._rounds, self._checks, self._procedure),
            *(self._sheet, self._notes, self._lead),
        ):
            there(file)
        procedure = self._procedure.content
        folders = folders_of(crew)
        roles = tuple(Role(*each) for each in folders.items()) or procedure.roles
        old = [
            OldHandover(role, f"docs/{document.name}", document.content)
            for role, places in _places(roles, crew, procedure.old_folders).items()
            if (document := next(filter(there, map(self._old_handover, places)), None))
        ]
        team = Team(
            roles=roles,
            jobs=procedure.jobs,
            unclear=self._procedure.name in unreadable,
            due=procedure.due,
            former=Former(self._rounds.content, self._checks.content),
            old_handovers=tuple(old),
            leftover=Leftover(self._sheet.text, self._sheet.content.decisions, self._notes.content),
            rules=OldRules(self._rule_files()),
        )
        return Look(team, tuple(dict.fromkeys(unreadable)), self._sheet.content.unread)

    def _rule_files(self) -> tuple[RuleFile, ...]:
        files = (self._procedure, self._lead, self._sheet)
        return tuple(RuleFile(file.name, file.text) for file in files if file.known)

    def _old_handover(self, folder: str) -> _Document[datetime | None]:
        return self._old.setdefault(folder, _Document(f"{folder}/{NAME}", _written, None))


def _places(
    roles: Sequence[Role],
    crew: Mapping[str, Sequence[str]],
    old_folders: Mapping[str, Sequence[str]],
) -> Mapping[str, Sequence[str]]:
    """Je Rolle, wo ihre Übergabe von früher liegen kann, das Wahrscheinlichste zuerst. In der
    Tabelle heißt sie vielleicht noch wie früher, und ihr Ordner erst recht."""
    today = {old.casefold(): role for role, earlier in crew.items() for old in earlier}
    today |= {role.casefold(): role for role in crew}  # Ein Name von heute geht vor.
    places = {role.name: list[str]() for role in roles}
    for name, folders in old_folders.items():
        places.setdefault(today.get(name.casefold(), name), []).extend(folders)
    for role in roles:
        earlier = folders_of(reversed(crew.get(role.name, ())))
        places[role.name] += [role.folder, *earlier.values()]
    return {role: tuple(dict.fromkeys(folders)) for role, folders in places.items()}


def _written(page: Page) -> datetime | None:
    return None if is_untouched(page.text) else page.changed
