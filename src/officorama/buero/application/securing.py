"""Die Ansicht „Sicherung“: zurückgehen, Zielordner und lesbare Kopie (docs/spec.md, 3.10)."""

import asyncio
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass

from officorama.board.application.copying import Project
from officorama.board.application.safekeeping import Preview, Standing
from officorama.board.domain.backups import Backup
from officorama.board.domain.refusals import BoardError
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Office, Offices
from officorama.buero.ports.safety import Guard
from officorama.shared.language import Sentence


@dataclass(frozen=True, slots=True)
class Vaults:
    """Was die Ansicht zeigt, bevor der Nutzer etwas wählt."""

    folder: str
    chosen: bool
    """Der Nutzer hat ihn selbst gewählt."""
    same_drive: bool
    standing: Standing
    kept: Sequence[Backup]
    copy: bool
    copy_problem: Sentence | None
    """Warum im Projekt gerade nicht die Kopie des Büros liegt."""


class Securing:
    def __init__(
        self, guard: Guard, offices: Callable[[], Offices], changed: Callable[[], None]
    ) -> None:
        self._guard = guard
        self._offices = offices
        self._changed = changed
        """Damit Stand und Quellen es gleich zeigen."""

    @property
    def folder(self) -> str:
        """Wo die Sicherungen gerade liegen."""
        return self._guard.keeping.vault.folder

    async def look(self, office: str) -> Vaults:
        return await asyncio.to_thread(self._look, self._known(office))

    async def preview(self, office: str, backup: str) -> Preview:
        return await asyncio.to_thread(self._guard.keeping.preview, self._known(office).id, backup)

    async def restore(self, office: str, backup: str, change: int | None) -> None:
        """Siehe `Safekeeping.restore`."""
        found = self._known(office)
        await asyncio.to_thread(self._guard.keeping.restore, found.id, backup, change)
        self._changed()

    async def choose_folder(self, folder: str | None) -> None:
        """Gleich danach entsteht dort die erste Sicherung."""
        # „Als Pfad kopieren“ im Explorer setzt Anführungszeichen darum.
        chosen = folder.strip().strip('"').strip() if folder else None
        await asyncio.to_thread(self._guard.settings.choose_folder, chosen)
        await asyncio.to_thread(self._guard.keeping.attend)
        self._changed()

    async def want_copy(self, office: str, wanted: bool) -> None:
        """Beim Einschalten entsteht sie sofort. Geht das nicht, bleibt der Schalter aus."""
        found = self._known(office)
        if wanted:
            if not found.found:
                raise NoFolderError
            await asyncio.to_thread(self._guard.copying.write, project_of(found))
        await asyncio.to_thread(self._guard.settings.want_copy, office, wanted)
        self._changed()

    def name_of(self, office: str) -> str | None:
        """`None`, wenn es gerade nicht offen ist: Sein Board kommt trotzdem zurück."""
        return next((each.name for each in self._offices() if each.id == office), None)

    def _look(self, office: Office) -> Vaults:
        keeping, problem = self._guard.keeping, None
        # Gleich nach einer Änderung hat die Quelle der Büros noch nicht wieder gelesen.
        saved = self._guard.settings.wants_copy(office.id)
        copy = office.copy if saved is None else saved
        if copy and office.found:
            with suppress(BoardError):  # Dass das Board nicht lesbar ist, steht schon oben.
                problem = self._guard.copying.refresh([project_of(office)]).get(office.id)
        vault = keeping.vault
        return Vaults(
            folder=vault.folder,
            chosen=vault.elsewhere,
            same_drive=vault.same_drive(),
            standing=keeping.attend(),
            kept=keeping.kept(),
            copy=copy,
            copy_problem=problem,
        )

    def _known(self, office: str) -> Office:
        for each in self._offices():
            if each.id == office:
                return each
        raise UnknownOfficeError


def project_of(office: Office) -> Project:
    return Project(office.id, office.name, office.folder, office.language)
