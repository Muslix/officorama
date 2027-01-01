"""Zielordner der Sicherungen und der Schalter für die Kopie, in den Einstellungen."""

import contextlib
import os

from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.domain.offices import copy_wanted, with_copy
from officorama.buero.ports.safety import SafeFolderError, SafetySettings
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import sentence


class OwnSafety(SafetySettings):
    def __init__(self, settings: Settings, folders: Folders) -> None:
        self._settings = settings
        self._folders = folders
        self._last: str | None = None

    def folder(self) -> str | None:
        """Der gewählte. Ist die Datei gerade kaputt, gilt, was zuletzt galt."""
        with contextlib.suppress(SourceError):
            self._last = self._settings.backup_folder()
        return self._last

    def choose_folder(self, folder: str | None) -> None:
        path = None
        if folder is not None:
            if not os.path.isabs(folder):
                raise SafeFolderError(sentence("backup.no_path"))
            path = os.path.abspath(folder)  # `resolve` machte aus einem Netzlaufwerk seinen Server.
            if not self._folders.there([path]):
                raise SafeFolderError(sentence("backup.not_there", folder=path))
        self._settings.keep_backup_folder(path)

    def want_copy(self, office: str, wanted: bool) -> None:
        self._settings.change_offices(lambda offices: with_copy(offices, office, wanted))

    def wants_copy(self, office: str) -> bool | None:
        with contextlib.suppress(SourceError):
            return copy_wanted(self._settings.offices(), office)
        return None
