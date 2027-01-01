"""Die Quelle „Büros“: die angehängten Ordner aus den Einstellungen."""

import contextlib
from dataclasses import replace

from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.proposed_roles import ProposedRoles
from officorama.buero.domain.readings import Offices
from officorama.buero.ports.sources import Reading, SourceError


class AttachedOffices:
    name = "Büros"  # kein Text: So heißt die Quelle.
    interval = 5.0

    def __init__(self, settings: Settings, folders: Folders, proposed: ProposedRoles) -> None:
        self._settings = settings
        self._folders = folders
        self._proposed = proposed
        self._last: Offices = ()
        self._missing: frozenset[str] = frozenset()

    def read(self) -> Reading[Offices]:
        folders = {office.folder for office in self._settings.offices()}
        self._missing = frozenset(folders - self._folders.there(folders))
        self._proposed.look(self.current())
        return Reading(self.current())

    def current(self) -> Offices:
        """Für die anderen Quellen, sofort. Ist die Datei gerade kaputt, gilt, was zuletzt galt."""
        with contextlib.suppress(SourceError):
            self._last = self._settings.offices()
        return tuple(
            replace(self._proposed.of(office), found=office.folder not in self._missing)
            for office in self._last
        )
