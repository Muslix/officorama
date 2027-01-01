"""Die Git-Ansicht (docs/spec.md, 3.4). Sie fragt Git erst, wenn der Nutzer sie öffnet."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.buero.domain.branches import GitView, Maker, is_news, maker_of, viewed
from officorama.buero.domain.closing import own_work
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Checkout, Office, Person, Safety
from officorama.buero.domain.state import Readings
from officorama.buero.ports.branches import GitBook
from officorama.git.domain.branches import CommitContent, FileChange
from officorama.git.domain.repository import Repository
from officorama.team.domain.team import Role


@dataclass(frozen=True, slots=True)
class _Known:
    """Was das Büro ohnehin weiß."""

    office: Office
    checkout: Checkout
    people: list[Person]
    roles: tuple[Role, ...]


class Branching:
    def __init__(
        self,
        book: GitBook,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
        changed: Callable[[], None],
    ) -> None:
        self._book = book
        self._readings = readings
        self._now = now
        self._changed = changed
        """Damit die Wand dasselbe zeigt."""

    async def look(self, office: str, count: int) -> GitView:
        overview = await asyncio.to_thread(self._book.overview, self._known(office).office, count)
        # Inzwischen kann jemand gekommen oder gegangen sein.
        known = self._known(office)
        if is_news(overview, known.checkout):
            self._changed()
        view = viewed(overview, known.checkout, known.people, known.roles)
        return replace(view, after=known.office.catching.after)

    async def commit(self, office: str, commit: str) -> tuple[CommitContent, Maker]:
        known = self._known(office)
        content = await asyncio.to_thread(self._book.content, known.office, commit)
        written = content.logged.commit
        return content, maker_of(written, known.checkout, known.people, known.roles)

    async def change(self, office: str, commit: str, path: str) -> FileChange:
        return await asyncio.to_thread(self._book.change, self._known(office).office, commit, path)

    async def picture(self, office: str, commit: str, path: str) -> bytes:
        return await asyncio.to_thread(self._book.picture, self._known(office).office, commit, path)

    def _known(self, office: str) -> _Known:
        readings = self._readings()
        found = next((each for each in readings.offices if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        # Vor der ersten Runde fehlt, wer wo arbeitet. Danach fragt die Seite noch einmal.
        checkout = readings.checkouts.get(office) or Checkout(Repository(self._now()))
        team = readings.teams.get(office)
        return _Known(
            found,
            _own(checkout, readings.safety, office),
            [person for person in readings.people if person.office == office],
            team.roles if team else (),
        )


def _own(checkout: Checkout, safety: Safety, office: str) -> Checkout:
    return (own_work(checkout) or checkout) if office in safety.copied else checkout
