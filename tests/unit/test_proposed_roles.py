"""Wann das Büro nachsieht, welche Rollen „Team einrichten“ vorschlägt, und was es sich merkt."""

from dataclasses import replace
from pathlib import Path

import pytest

from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.proposed_roles import AGAIN, ProposedRoles
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.readings import Office
from officorama.buero.domain.recasting import with_role
from officorama.shared.language import Language
from officorama.team.domain.projects import Proposal, proposal
from officorama.team.domain.team import Job
from tests.unit.proposing import proposing

UNCLEAR = ("Leitung", "Programmierung", "Test", "Prüfer")
WEBSITE = ("Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer")
HARBOUR = Office("hafen", "Hafen", "D:\\Hafen")


class Look:
    def __init__(self) -> None:
        self.names: dict[str, list[str]] = {}
        self.asked: list[str] = []
        self.time = 0.0
        self.proposed = ProposedRoles(self.propose, lambda: self.time)

    def propose(self, folder: str, language: Language) -> Proposal:
        self.asked.append(folder)
        return proposal(self.names.get(folder), language)

    def of(self, office: Office) -> tuple[str, ...]:
        return self.proposed.of(office).proposed


def test_it_looks_again_after_a_while() -> None:
    look = Look()
    assert look.of(HARBOUR) == ()
    look.proposed.look((HARBOUR,))
    look.names[HARBOUR.folder] = ["index.html"]
    look.time = AGAIN - 1
    look.proposed.look((HARBOUR,))
    assert (look.of(HARBOUR), len(look.asked)) == (UNCLEAR, 1)
    look.time = AGAIN
    look.proposed.look((HARBOUR,))
    assert (look.of(HARBOUR), len(look.asked)) == (WEBSITE, 2)


def test_a_folder_that_is_gone_changes_nothing() -> None:
    look = Look()
    look.names[HARBOUR.folder] = ["index.html"]
    look.proposed.look((HARBOUR,))
    look.names, look.time = {}, AGAIN
    look.proposed.look((replace(HARBOUR, found=False),))
    assert (look.of(HARBOUR), len(look.asked)) == (WEBSITE, 1)


def test_an_office_with_its_own_roles_is_left_alone() -> None:
    look = Look()
    look.proposed.look((replace(HARBOUR, roles=OfficeRoles(own=(Job("Leitung", ""),))),))
    assert look.asked == []


def test_the_roles_are_called_as_when_the_office_was_opened() -> None:
    look = Look()
    office = replace(HARBOUR, roles=OfficeRoles(language=Language.ENGLISH))
    look.proposed.look((office,))
    assert look.of(office) == ("Lead", "Programming", "Test", "Examiner")


@pytest.mark.parametrize(
    ("names", "roles"),
    [
        (["project.godot"], ("Leitung", "Spiel", "Grafik", "Test", "Prüfer")),
        (["index.html"], WEBSITE),
        (["1.docx", "2.docx", "3.docx"], ("Leitung", "Recherche", "Texte", "Prüfer")),
        (["daten.csv"], UNCLEAR),
        ([], UNCLEAR),
    ],
)
def test_right_after_opening_it_offers_what_the_founding_suggests(
    tmp_path: Path, names: list[str], roles: tuple[str, ...]
) -> None:
    folder = tmp_path / "Projekt"
    folder.mkdir()
    for name in names:
        (folder / name).touch()
    settings, folders, proposed = Settings(tmp_path / "eigenes"), Folders(), proposing()
    offices = AttachedOffices(settings, folders, proposed)
    attachments = OfficeFolders(settings, folders, proposed, lambda: (), None)
    identifier = attachments.open(str(folder))

    def offered() -> tuple[str, ...]:
        [office] = offices.current()
        return tuple(offer.role for offer in crew_of(office, None).offers())

    assert offered() == roles
    again = AttachedOffices(settings, folders, proposing())  # Nach einem Neustart.
    [office] = again.read().value
    assert office.proposed == roles
    # Was es nur vorschlägt, steht in keiner Datei. Erst eine Änderung macht daraus eine Liste.
    [saved] = settings.offices()
    assert (saved.proposed, saved.roles) == ((), OfficeRoles())
    seen: list[tuple[str, ...]] = []

    def change(place: Office) -> Office:
        seen.append(place.proposed)
        return with_role(replace(place, roles=OfficeRoles(own=(Job("Leitung", ""),))), RACE)

    attachments.change(identifier, change)
    assert (seen, offered()) == ([roles], ("Leitung", "Regatten"))


RACE = Job("Regatten", "pflegt die Termine")


def test_without_its_folder_an_office_offers_what_fits_everywhere(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "eigenes")
    settings.change_offices(lambda _: (Office("", "Weg", str(tmp_path / "weg")),))
    [office] = AttachedOffices(settings, Folders(), proposing()).read().value
    assert (office.found, office.proposed) == (False, ())
    assert tuple(offer.role for offer in crew_of(office, None).offers()) == UNCLEAR
