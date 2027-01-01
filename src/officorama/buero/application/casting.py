"""Rollen dazunehmen, ändern, ausblenden und zurückholen, auch wenn das Team schon läuft
(docs/spec.md, Abschnitt 10)."""

import asyncio
from collections.abc import Callable

from officorama.board.domain.roster import Roster
from officorama.buero.application.rolebook import RoleBook
from officorama.buero.domain.offers import is_read, table_of
from officorama.buero.domain.offices import NoFolderError
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Office, Offices, Teams
from officorama.buero.domain.recasting import (
    CrewRefusedError,
    proper_name,
    with_change,
    with_equipment,
    with_role,
    with_role_back,
    without_role,
)
from officorama.buero.domain.roles import KNOWN_ROLES
from officorama.buero.ports.attachments import Attachments
from officorama.shared.language import sentence
from officorama.steuerung.domain.models import ModelChoice
from officorama.team.domain.team import Job, Team


class Casting:
    """Geprüft wird erst beim Speichern, unter seiner Sperre: Zwei schnelle Klicks sehen
    einander."""

    def __init__(
        self,
        attachments: Attachments,
        book: RoleBook,
        offices: Callable[[], Offices],
        teams: Callable[[], Teams],
        busy: Callable[[str, str], bool],
        told: Callable[[str, Roster, Roster], None],
        changed: Callable[[], None],
    ) -> None:
        """`busy`: Hat in diesem Büro gerade jemand diese Rolle, oder startet er eben mit ihr?
        `told`: In diesem Büro gelten jetzt andere Rollen, vorher und nachher."""
        self._attachments = attachments
        self._book = book
        self._offices = offices
        self._teams = teams
        self._busy = busy
        self._told = told
        self._changed = changed

    async def add(
        self, office: str, job: Job, model: ModelChoice | None = None, outfit: Outfit | None = None
    ) -> str:
        """Alles in einem Schritt: Eine Rolle ohne die Wahl des Nutzers gibt es nie. Liefert, wie
        sie heißt."""
        name = proper_name(job.role)

        def change(place: Office) -> Office:
            return with_equipment(with_role(place, job), name, model, outfit)

        await self._recast(office, change)
        return name

    async def edit(self, office: str, role: str, job: Job) -> None:
        await self._recast(office, lambda place: with_change(place, role, job))

    async def take_table(self, office: str) -> None:
        """Übernimmt, was in der Tabelle in `ABLAUF.md` anders steht als im Büro."""
        team = self._teams().get(office)
        if team is None or not table_of(team):  # Sonst gölten danach die vorgeschlagenen.
            raise CrewRefusedError(sentence("crew.not_read"))
        self._told(office, *await asyncio.to_thread(self._book.take, office, team))
        self._changed()

    async def hide(self, office: str, role: str) -> None:
        await self._change(
            office,
            lambda place: without_role(
                place, self._team(place), role, taken=self._busy(office, role)
            ),
        )

    async def show(self, office: str, role: str) -> None:
        await self._change(office, lambda place: with_role_back(place, self._team(place), role))

    async def _recast(self, office: str, change: Callable[[Office], Office]) -> None:
        taken = [role for role in KNOWN_ROLES if self._busy(office, role)]
        news = await asyncio.to_thread(
            self._book.change, office, change, team=self._team, taken=taken
        )
        self._told(office, *news)
        self._changed()

    async def _change(self, office: str, change: Callable[[Office], Office]) -> None:
        """Was nur auf diesem PC gilt."""
        await asyncio.to_thread(self._attachments.change, office, change)
        self._changed()

    def _team(self, office: Office) -> Team | None:
        if any(each.id == office.id and not each.found for each in self._offices()):
            raise NoFolderError
        team = self._teams().get(office.id)
        if not is_read(office, team):
            raise CrewRefusedError(sentence("crew.not_read"))
        return team
