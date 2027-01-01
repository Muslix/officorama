"""Büros eröffnen, umbenennen und schließen in der Vorführung. Gilt, bis das Programm endet.

Die Ordner sind erfunden, deshalb fragt hier niemand, ob es sie gibt. Der Ordnerdialog „wählt“ den
ersten Vorschlag.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import PureWindowsPath
from threading import Lock

from officorama.buero.adapters.demo_script import (
    Script,
    ScriptOffice,
    ScriptSquad,
    ScriptTemplate,
)
from officorama.buero.domain.crew import Change, OfficeRoles
from officorama.buero.domain.merging import OfficeMerging
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offices import (
    FolderRefusedError,
    changed,
    closed,
    name_of,
    office_of,
    opened,
    renamed,
    with_copy,
    with_model,
    with_outfit,
)
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Office, Offices
from officorama.buero.domain.squads import Squad, SquadMember
from officorama.buero.domain.templates import Template
from officorama.buero.ports.attachments import Attachments, FolderDialog
from officorama.shared.language import Language, sentence
from officorama.shared.office import office_id
from officorama.sitzungen.domain.places import Place
from officorama.steuerung.domain.models import ModelChoice


class DemoOffices(Attachments, FolderDialog):
    def __init__(
        self,
        script: Script,
        proposed: Callable[[Office], Office],
        *,
        opened: bool = True,
        recent: bool = True,
    ) -> None:
        """`proposed`: mit den Rollen, die „Team einrichten“ dort vorschlägt. Ohne `opened` ist noch
        kein Büro eröffnet, ohne `recent` gibt es keinen Ordner vorzuschlagen."""
        self._proposed = proposed
        self._recent = tuple(
            Place(row.folder, script.begin - timedelta(hours=row.hours_ago))
            for row in (script.recent if recent else ())
        )
        self._language = script.language
        self._scripted = {
            office_id(row.folder): _with_equipped(
                Office(
                    row.id,
                    row.name,
                    row.folder,
                    wall=row.wall,
                    models=_models(row),
                    outfits=row.outfits,
                    merging=OfficeMerging(row.check),
                    language=script.language,
                    roles=_roles(row, script.language),
                    squads=tuple(map(_squad, row.squads)),
                    templates=tuple(map(_template, row.templates)),
                ),
                proposed,
            )
            for row in script.offices
        }
        self._offices: Offices = tuple(self._scripted.values()) if opened else ()
        self.never_opened = not opened
        self._lock = Lock()
        self.saves = 0
        """Wie oft sich an den Büros schon etwas geändert hat."""

    def offices(self) -> Offices:
        return self._offices

    @property
    def dialog(self) -> FolderDialog:
        return self

    def choose(self) -> str | None:
        return next((place.folder for place in self.recent()), None)

    def open(self, folder: str) -> str:
        if not PureWindowsPath(folder).is_absolute():
            raise FolderRefusedError(sentence("offices.no_path"))
        identifier = office_id(folder)
        new = self._scripted.get(identifier) or self._proposed(
            Office(
                identifier,
                name_of(folder),
                folder,
                language=self._language,
                roles=OfficeRoles(language=self._language),
            )
        )
        with self._lock:
            self._offices, office = opened(self._offices, new)
            self.never_opened = False
            self.saves += 1
        return office.id

    def change_all(self, change: Callable[[Offices], Offices]) -> None:
        with self._lock:
            self._offices = change(self._offices)
            self.saves += 1

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        self.change_all(lambda offices: changed(offices, office, change))

    def rename(self, office: str, name: str) -> None:
        self.change_all(lambda offices: renamed(offices, office, name))

    def choose_model(self, office: str, role: str | None, choice: ModelChoice) -> None:
        self.change_all(lambda offices: with_model(offices, office, role, choice))

    def choose_outfit(self, office: str, role: str, outfit: Outfit | None) -> None:
        self.change_all(lambda offices: with_outfit(offices, office, role, outfit))

    def want_copy(self, office: str, wanted: bool) -> None:
        self.change_all(lambda offices: with_copy(offices, office, wanted))

    def close(self, office: str) -> None:
        self.change_all(lambda offices: closed(offices, office))

    def recent(self) -> tuple[Place, ...]:
        offices = self._offices
        return tuple(place for place in self._recent if office_of(place.folder, offices) is None)


def _roles(office: ScriptOffice, language: Language) -> OfficeRoles:
    file = {role.name: role.does for role in office.team.roles} if office.team else {}
    changed = (
        Change(row.role, row.name, row.does, file.get(row.role, "")) for row in office.changed_roles
    )
    return OfficeRoles(changed=tuple(changed), hidden=office.hidden_roles, language=language)


def _with_equipped(office: Office, proposed: Callable[[Office], Office]) -> Office:
    """Wem er schon etwas auf den Tisch gestellt hat, der steht auch zur Wahl. Am echten PC hätte
    das Büro damit ein Team; hier soll sich „Team einrichten“ noch ausprobieren lassen."""
    office = proposed(office)
    return replace(office, proposed=tuple(dict.fromkeys((*office.proposed, *office.outfits))))


def _squad(row: ScriptSquad) -> Squad:
    return Squad(
        row.name,
        tuple(
            SquadMember(
                each.role,
                each.runs and ModelChoice(each.runs.model, each.runs.effort),
                each.resume,
                each.task,
            )
            for each in row.members
        ),
    )


def _template(row: ScriptTemplate) -> Template:
    return Template(row.name, row.role, ModelChoice(row.runs.model, row.runs.effort), row.task)


def _models(office: ScriptOffice) -> OfficeModels:
    rows = office.models.items()
    return OfficeModels(roles={role: ModelChoice(row.model, row.effort) for role, row in rows})
