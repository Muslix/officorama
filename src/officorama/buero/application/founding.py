"""„Team einrichten“ für ein Büro: Rollen und erste Arbeitsregeln kommen ans Board, im Projekt
entsteht nichts (docs/spec.md, Abschnitt 10)."""

import asyncio
from collections.abc import Callable, Sequence

from officorama.board.application.guiding import Wanted
from officorama.buero.application.rolebook import AlreadyFoundedError, RoleBook
from officorama.buero.domain.offers import is_read, own_name, table_of
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Desk, Office, Offices, Teams
from officorama.buero.domain.recasting import CrewRefusedError, with_founded
from officorama.buero.ports.founding import Founder
from officorama.buero.ports.places import Floor
from officorama.shared.language import sentence
from officorama.team.domain.founding import crew_from
from officorama.team.domain.projects import Proposal
from officorama.team.domain.starters import Starter, starters
from officorama.team.domain.team import Job


class Founding:
    def __init__(
        self,
        founder: Founder,
        book: RoleBook,
        offices: Callable[[], Offices],
        teams: Callable[[], Teams],
        changed: Callable[[], None],
        floor: Floor | None = None,
    ) -> None:
        self._founder = founder
        self._book = book
        self._offices = offices
        self._teams = teams
        self._changed = changed
        """Damit das Team gleich da ist."""
        self._floor = floor

    async def propose(self, office: str) -> Proposal:
        found = self._known(office)
        return await asyncio.to_thread(self._founder.propose, found.folder, found.language)

    def rules(self, office: str, crew: Sequence[Job]) -> tuple[Starter, ...]:
        """Mit diesen Regeln könnte das Team anfangen."""
        found = self._known(office)
        roles = [own_name(job.role) or job.role for job in crew_from(crew)]
        return starters(roles, found.language)

    async def places(self, office: str, crew: Sequence[Job]) -> tuple[Desk | None, ...]:
        """Wo jede Rolle säße, in derselben Reihenfolge."""
        if self._floor is None:
            return (None,) * len(crew)
        roles = [own_name(job.role) or job.role for job in crew]
        places = await asyncio.to_thread(self._floor.places_for, office, roles)
        return tuple(places.get(role) for role in roles)

    async def found(self, office: str, crew: Sequence[Job], rules: Sequence[Wanted]) -> None:
        """Danach hat das Büro genau diese Rollen und diese Regeln."""
        found = self._known(office)
        try:
            await asyncio.to_thread(self._found, found, crew, rules)
        finally:
            self._changed()  # Auch nach einem Abbruch kann schon etwas dastehen.

    def _found(self, office: Office, crew: Sequence[Job], rules: Sequence[Wanted]) -> None:
        def change(place: Office) -> Office:
            team = self._teams().get(place.id)
            if not is_read(place, team):
                raise CrewRefusedError(sentence("crew.not_read"))
            if table_of(team):
                raise AlreadyFoundedError  # Gleich übernimmt das Büro die aus der Datei.
            return with_founded(place, crew)

        self._book.found(office.id, change, rules)

    def _known(self, office: str) -> Office:
        found = next((each for each in self._offices() if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        if not found.found:
            raise NoFolderError
        return found
