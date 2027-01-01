"""Eröffnen, Umbenennen und Schließen am echten PC. Geschrieben wird nur in die Einstellungen."""

import os
from collections.abc import Callable, Iterable

from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.proposed_roles import ProposedRoles
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.offices import (
    FolderRefusedError,
    changed,
    closed,
    name_of,
    office_of,
    opened,
    renamed,
    with_model,
    with_outfit,
)
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Office
from officorama.buero.ports.attachments import Attachments, FolderDialog
from officorama.shared.language import Language, sentence
from officorama.shared.office import office_id
from officorama.sitzungen.domain.places import Place
from officorama.steuerung.domain.models import ModelChoice

SHOWN = 6
"""So viele Vorschläge stehen neben dem Dialog."""


class OfficeFolders(Attachments):
    def __init__(
        self,
        settings: Settings,
        folders: Folders,
        proposed: ProposedRoles,
        places: Callable[[], Iterable[Place]],
        dialog: FolderDialog | None,
        spoken: Callable[[str], Language] = lambda _: Language.GERMAN,
    ) -> None:
        self._settings = settings
        self._folders = folders
        self._proposed = proposed
        self._places = places
        self._dialog = dialog
        self._spoken = spoken
        """In welcher Sprache das Büro an die Sitzungen in einem Ordner schreiben soll."""

    @property
    def dialog(self) -> FolderDialog | None:
        return self._dialog

    def open(self, folder: str) -> str:
        if not os.path.isabs(folder):
            raise FolderRefusedError(sentence("offices.no_path"))
        path = os.path.abspath(folder)  # `resolve` machte aus einem Netzlaufwerk seinen Server.
        identifier = office_id(path)
        if any(office.id == identifier for office in self._settings.offices()):
            return identifier  # Auch wenn sein Laufwerk gerade fehlt.
        if not self._folders.there([path]):
            raise FolderRefusedError(sentence("backup.not_there", folder=path))
        # Nur beim Eröffnen. Später wechselt sie der Nutzer, und die Rollen heißen weiter so.
        language = self._spoken(path)
        roles = OfficeRoles(language=language)
        new = Office(identifier, name_of(path), path, roles=roles, language=language)
        self._proposed.ask(new)  # Damit gleich die richtigen Rollen zur Wahl stehen.
        self._settings.change_offices(lambda offices: opened(offices, new)[0])
        return identifier

    def rename(self, office: str, name: str) -> None:
        self._settings.change_offices(lambda offices: renamed(offices, office, name))

    def choose_model(self, office: str, role: str | None, choice: ModelChoice) -> None:
        self._settings.change_offices(lambda offices: with_model(offices, office, role, choice))

    def choose_outfit(self, office: str, role: str, outfit: Outfit | None) -> None:
        self._settings.change_offices(lambda offices: with_outfit(offices, office, role, outfit))

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        # In der Datei steht nicht, was das Büro hier vorschlägt. Ändert der Nutzer daran etwas,
        # wird daraus seine eigene Liste.
        self._settings.change_offices(
            lambda offices: changed(offices, office, lambda place: change(self._proposed.of(place)))
        )

    def close(self, office: str) -> None:
        self._settings.change_offices(lambda offices: closed(offices, office))

    def recent(self) -> tuple[Place, ...]:
        offices = self._settings.offices()
        new = [place for place in self._places() if office_of(place.folder, offices) is None]
        candidates = new[: SHOWN * 4]  # Alte Ordner sind oft schon gelöscht.
        there = self._folders.there(place.folder for place in candidates)
        return tuple(place for place in candidates if place.folder in there)[:SHOWN]
