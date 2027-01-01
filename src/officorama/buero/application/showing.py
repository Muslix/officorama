"""Die Mediathek eines Büros (docs/spec.md, 3.11): was da ist, von wem es ist und wie der Nutzer es
ordnet."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace

from officorama.buero.domain.commits import credited, whose
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Checkouts, Office, Offices, People, Person, Teams
from officorama.buero.ports.attachments import Attachments
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.application.comparing import Comparing, Earlier
from officorama.mediathek.application.tidying import Tidying
from officorama.mediathek.domain.details import Details, Made
from officorama.mediathek.domain.findings import Survey
from officorama.mediathek.domain.glance import Glance, glanced
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import File, Opened
from officorama.mediathek.domain.order import MOST_ADDED, Group, Order
from officorama.mediathek.domain.refusals import (
    FolderRefusedError,
    UnknownMediumError,
    UnreadableError,
)
from officorama.mediathek.domain.sprites import Sprite
from officorama.mediathek.domain.versions import Version
from officorama.team.domain.team import Role


@dataclass(frozen=True, slots=True)
class Look:
    details: Details
    group: Group
    person: Person | None
    role: Role | None
    """Von wem der letzte Commit ist (3.4). Beides `None` heißt: vom Team."""


@dataclass(frozen=True, slots=True)
class Former:
    """Eine andere Fassung und wer sie gemacht hat, wie bei `Look`."""

    version: Version
    person: Person | None
    role: Role | None


class Showing:
    def __init__(
        self,
        browsing: Browsing,
        attachments: Attachments,
        offices: Callable[[], Offices],
        people: Callable[[], People],
        teams: Callable[[], Teams],
        checkouts: Callable[[], Checkouts],
        changed: Callable[[], None],
    ) -> None:
        self._browsing = browsing
        self._tidying = Tidying(browsing)
        self._comparing = Comparing(browsing)
        self._attachments = attachments
        self._offices = offices
        self._people = people
        self._teams = teams
        self._checkouts = checkouts
        self._changed = changed
        self._drawing = asyncio.Lock()
        """Wer auf sein Vorschaubild wartet, hält so keinen Thread fest."""

    async def library(self, office: str, *, known: bool) -> Library:
        """`known`: Die Seite hat die Liste schon und fragt nur, ob sich etwas geändert hat."""
        place = self.place(office)
        read = self._browsing.follow if known else self._browsing.open
        return await asyncio.to_thread(read, place.folder, place.media)

    async def details(self, office: str, entry: str) -> Look:
        place = self.place(office)
        details = await asyncio.to_thread(self._browsing.details, place.folder, place.media, entry)
        person, role = self.maker(office, details.made) if details.made else (None, None)
        return Look(details, details.group, person, role)

    async def file(self, office: str, file: str) -> tuple[File, str, Opened]:
        place = self.place(office)
        return await asyncio.to_thread(self._browsing.file, place.folder, place.media, file)

    async def past(self, office: str, entry: str, file: str | None) -> tuple[Former, ...]:
        """Frühere Fassungen einer Datei oder, ohne `file`, des ganzen Sprites, danach neuere aus
        anderen Branches."""
        place = self.place(office)
        asked = place.folder, place.media, entry, file
        past = await asyncio.to_thread(self._comparing.past, *asked)
        return tuple(
            Former(version, *self.maker(office, version.made))
            for version in (*past.earlier, *past.branches)
        )

    async def earlier_sprite(self, office: str, entry: str, commit: str) -> Earlier:
        folder = self.place(office).folder
        return await asyncio.to_thread(self._comparing.sprite, folder, entry, commit)

    async def earlier_file(self, office: str, commit: str, file: str) -> tuple[str, Opened]:
        folder = self.place(office).folder
        return await asyncio.to_thread(self._comparing.file, folder, commit, file)

    async def reveal(self, office: str, entry: str, file: str) -> None:
        """Öffnet den Explorer. Wirft auch `NoExplorerError`."""
        place = self.place(office)
        await asyncio.to_thread(self._browsing.reveal, place.folder, place.media, entry, file)

    async def glance(self, office: str) -> Glance | None:
        """Was im Regal steht. `None`, wenn sich das gerade nicht sagen lässt: Danach hat niemand
        gefragt, also gibt es auch keine Absage."""
        try:
            return glanced(await self.library(office, known=True))
        except UnknownOfficeError, NoFolderError, UnreadableError:
            return None

    async def preview(self, office: str, file: str) -> bytes:
        return await self.drawn(office, file, self._browsing.kept_preview, self._browsing.preview)

    async def sprite(self, office: str, entry: str) -> Sprite:
        place = self.place(office)
        return await asyncio.to_thread(self._browsing.sprite, place.folder, place.media, entry)

    async def sprite_preview(self, office: str, entry: str) -> bytes:
        browsing = self._browsing
        return await self.drawn(office, entry, browsing.kept_sprite, browsing.draw_sprite)

    async def survey(self, office: str) -> tuple[Survey, Order]:
        """Was aufzuräumen wäre, und was davon für den Nutzer schon in Ordnung ist."""
        place = self.place(office)
        survey = await asyncio.to_thread(self._tidying.look, place.folder, place.media)
        # Das dauert. Was der Nutzer inzwischen für in Ordnung erklärte, gilt schon.
        return survey, self.place(office).media

    async def settle(self, office: str, finding: str) -> None:
        """„Ist in Ordnung“: Der Befund kommt nicht wieder."""
        place = self.place(office)
        key = self._tidying.key(place.folder, place.media, finding)
        await self._arrange(office, lambda order: order.settle(key))

    async def unsettle(self, office: str, finding: str) -> None:
        place = self.place(office)
        key = self._tidying.key(place.folder, place.media, finding)
        await self._arrange(office, lambda order: order.unsettle(key))

    async def add(self, office: str, folder: str) -> None:
        """Wirft auch `FolderRefusedError`."""
        place = self.place(office)
        added = await asyncio.to_thread(self._browsing.folder, place.folder, folder)

        def with_folder(order: Order) -> Order:
            wider = order.add(added)
            if len(wider.added) > MOST_ADDED:
                raise FolderRefusedError
            return wider

        await self._arrange(office, with_folder)

    async def rename(self, office: str, group: str, name: str) -> None:
        folder = await self._folder(office, group)
        await self._arrange(office, lambda order: order.rename(folder, name))

    async def hide(self, office: str, group: str) -> None:
        folder = await self._folder(office, group)
        await self._arrange(office, lambda order: order.hide(folder))

    async def show(self, office: str, group: str) -> None:
        folder = await self._folder(office, group)
        await self._arrange(office, lambda order: order.show(folder))

    async def remove(self, office: str, group: str) -> None:
        """Nimmt einen dazugenommenen Ordner wieder aus der Liste. Andere gibt es hier nicht."""
        found = await self._group(office, group)
        if not found.added:
            raise UnknownMediumError
        await self._arrange(office, lambda order: order.remove(found.folder))

    async def drawn(
        self,
        office: str,
        wanted: str,
        kept: Callable[[str, Order, str], bytes | None],
        draw: Callable[[str, Order, str], bytes],
    ) -> bytes:
        """Eines nach dem anderen; was schon da ist, wartet nicht."""
        place = self.place(office)
        asked = place.folder, place.media, wanted
        if before := await asyncio.to_thread(kept, *asked):
            return before
        async with self._drawing:
            return await asyncio.to_thread(draw, *asked)

    async def _folder(self, office: str, group: str) -> str:
        return (await self._group(office, group)).folder

    async def _group(self, office: str, group: str) -> Group:
        place = self.place(office)
        library = await asyncio.to_thread(self._browsing.known, place.folder, place.media)
        if group not in library.groups:
            raise UnknownMediumError
        return library.groups[group]

    async def _arrange(self, office: str, change: Callable[[Order], Order]) -> None:
        def changed(place: Office) -> Office:
            return replace(place, media=change(place.media))

        await asyncio.to_thread(self._attachments.change, office, changed)
        self._changed()

    def place(self, office: str) -> Office:
        found = next((each for each in self._offices() if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        if not found.found:
            raise NoFolderError
        return found

    def maker(self, office: str, made: Made) -> tuple[Person | None, Role | None]:
        """Was Git seit gestern sah, weiß das Büro genauer: Es kennt den Worktree."""
        people = [person for person in self._people() if person.office == office]
        team, checkout = self._teams().get(office), self._checkouts().get(office)
        roles = team.roles if team else ()
        for credit in credited(checkout, people, roles) if checkout else ():
            if credit.commit.id == made.commit:
                return credit.person, credit.role
        return whose(made.docs, (), people, roles)
