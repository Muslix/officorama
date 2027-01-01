"""Pull Requests und Prüfungen in der Git-Ansicht (docs/spec.md, 3.16).

Verbunden wird nur, was der Nutzer für dieses Büro bestätigt hat, und nur mit dem Server, auf den
`origin` in diesem Augenblick zeigt.
"""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from threading import Thread

from officorama.buero.domain.branches import sitting_at
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Office, Person
from officorama.buero.domain.state import Readings
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.desks import DeskBook
from officorama.git.domain.refusals import KeyringError
from officorama.git.domain.remote import Remote, Service, is_token
from officorama.git.domain.requests import PullRequest, Seen
from officorama.shared.language import Sentence, SpokenError, sentence

UNTIL_READ = timedelta(seconds=5)
"""So lange gilt, was der Nutzer eben gewählt hat, auch wenn die Quelle der Büros noch das Alte
sagt."""


class NotConnectedError(SpokenError):
    """So lässt sich das nicht verbinden, oder es ist nicht verbunden."""


@dataclass(frozen=True, slots=True)
class DeskView:
    remote: Remote | None
    """Wohin `origin` zeigt, bei einer Verbindung mit der bestätigten Adresse; `None`, wenn das kein
    Server ist."""
    connected: bool
    before: str | None = None
    """Der Server, den der Nutzer bestätigt hat, wenn `origin` nicht mehr dorthin zeigt."""
    has_token: bool = False
    seen: Seen = field(default_factory=Seen)
    people: tuple[Person | None, ...] = ()
    """Zu jedem Pull Request, wer hier an seinem Branch sitzt."""


class Connecting:
    def __init__(
        self,
        book: DeskBook,
        attachments: Attachments,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
        changed: Callable[[], None],
    ) -> None:
        self._book = book
        self._attachments = attachments
        self._readings = readings
        self._now = now
        self._changed = changed
        """Damit der Stand gleich dasselbe sagt."""
        self._chosen: dict[str, tuple[datetime, str | None]] = {}

    async def look(self, office: str, *, fresh: bool = False) -> DeskView:
        """Wirft `UnknownOfficeError` und `RepositoryError`. Ein eigener Thread, auf den niemand
        wartet: In denen von asyncio hielte ein Server, der nicht antwortet, das Beenden auf.
        `fresh`: fragt den Dienst auch, wenn er eben erst antwortete."""
        answer: Future[DeskView] = Future()
        answer.set_running_or_notify_cancel()
        Thread(
            target=self._answer, args=(office, answer, fresh), name="dienst", daemon=True
        ).start()
        return await asyncio.wrap_future(answer)

    async def request(
        self, office: str, branch: str, *, asks: bool
    ) -> tuple[Sentence | None, str | None]:
        """Was dagegen spricht, diesen Branch ohne Pull Request zusammenzuführen, und wo der offen
        ist. `asks`: fragt den Dienst jetzt, und schweigt er, zählt nicht, was er früher sagte.
        Sonst gilt das Letzte, ohne jemanden zu fragen. Wirft wie `look`."""
        if asks:
            view = await self.look(office, fresh=True)
            seen = view.seen if view.connected else None
        else:
            contact = self._readings().contacts.get(office)
            server = self._office(office).connection.server
            seen = contact.seen if contact and contact.remote.server == server else None
        if seen is None:
            return None, None
        if asks and (seen.desk is None or seen.trouble):
            return sentence("merge.service_silent"), None
        if seen.desk is None:
            return None, None
        for each in seen.desk.requests:
            if each.branch == branch and not each.foreign:
                why = sentence("merge.request_open", number=str(each.number), branch=branch)
                return why, each.address
        if seen.desk.open > len(seen.desk.requests):
            # Der gesuchte kann einer von denen sein, die der Dienst nur zählt.
            shown, there = len(seen.desk.requests), seen.desk.open
            return sentence("merge.requests_unseen", shown=shown, open=there, branch=branch), None
        return None, None

    async def compare(self, office: str, main: str, branch: str) -> str | None:
        """Wo sich dafür ein Pull Request öffnen lässt; `None`, wenn das niemand weiß. Liest nur
        `origin` und fragt niemanden im Netz. Wirft wie `look`."""
        origin, there = await asyncio.to_thread(self._remotes, self._office(office))
        remote = there or (origin if origin and origin.certain else None)
        return remote.compare(main, branch) if remote else None

    async def connect(self, office: str, address: str) -> None:
        """Der Nutzer bestätigt den Server. Wirft wie `look`, dazu `NotConnectedError`, und wenn es
        sich nicht speichern lässt, `OSError` oder `SourceError`."""
        await asyncio.to_thread(self._connect, office, address)

    async def disconnect(self, office: str) -> None:
        """Löscht auch das Token, wenn kein anderes Büro es braucht. Wirft wie `connect`, dazu
        `KeyringError`: Dann ist die Verbindung aus, aber das Token noch da."""
        await asyncio.to_thread(self._choose, office, None)

    async def sign_in(self, office: str, token: str) -> None:
        """Wirft wie `connect`, dazu `KeyringError`."""
        await asyncio.to_thread(self._sign_in, office, token)

    def _answer(self, office: str, answer: Future[DeskView], fresh: bool) -> None:
        try:
            view = self._look(office, fresh=fresh)
        except Exception as error:
            answer.set_exception(error)
        else:
            answer.set_result(view)

    def _remotes(self, office: Office) -> tuple[Remote | None, Remote | None]:
        """Wohin `origin` zeigt, und dasselbe auf dem Server, den der Nutzer bestätigt hat."""
        origin, server = self._book.remote(office), office.connection.server
        return origin, origin.on(server) if origin and server else None

    def _look(self, identifier: str, *, fresh: bool) -> DeskView:
        office = self._office(identifier)
        origin, there = self._remotes(office)
        server = office.connection.server
        if there is None:
            # Was der alte Server sagte, gehört nicht mehr zu diesem Projekt.
            self._book.forget(identifier)
        if origin is None:
            return DeskView(None, connected=False, before=server)
        if there is None:
            return DeskView(origin, connected=False, before=server)
        seen = self._book.look(identifier, there, fresh=fresh)
        requests = seen.desk.requests if seen.desk else ()
        return DeskView(
            there,
            connected=True,
            has_token=self._has_token(there),
            seen=seen,
            people=tuple(self._person(identifier, each) for each in requests),
        )

    def _connect(self, identifier: str, address: str) -> None:
        origin = self._book.remote(self._office(identifier))
        if origin is None:
            raise NotConnectedError(sentence("forge.no_server"))
        there = origin.on(address)
        if there is None:
            raise NotConnectedError(_elsewhere(origin))
        self._choose(identifier, there.server)

    def _choose(self, identifier: str, server: str | None) -> None:
        before = self._office(identifier).connection.server

        def change(office: Office) -> Office:
            return replace(office, connection=replace(office.connection, server=server))

        self._attachments.change(identifier, change)
        self._chosen[identifier] = self._now(), server
        self._changed()
        if before and before != server and not self._used(before):
            self._book.sign_out(before)

    def _used(self, server: str) -> bool:
        """Ob noch ein Büro das Token für diesen Server braucht."""
        offices = [self._as_chosen(each) for each in self._readings().offices]
        return any(each.connection.server == server for each in offices)

    def _sign_in(self, identifier: str, token: str) -> None:
        office = self._office(identifier)
        origin = self._book.remote(office)
        there = origin.on(office.connection.server or "") if origin else None
        if there is None or there.service is not Service.FORGEJO:
            raise NotConnectedError(sentence("forge.connect_first"))
        if not is_token(token.strip()):
            raise NotConnectedError(sentence("forge.no_token"))
        self._book.sign_in(there.server, token.strip())

    def _has_token(self, remote: Remote) -> bool:
        if remote.service is not Service.FORGEJO:
            return False
        try:
            return self._book.has_token(remote.server)
        except KeyringError:  # Warum, sagt dann `Seen.trouble`.
            return False

    def _office(self, identifier: str) -> Office:
        offices = self._readings().offices
        office = next((each for each in offices if each.id == identifier), None)
        if office is None:
            raise UnknownOfficeError
        return self._as_chosen(office)

    def _as_chosen(self, office: Office) -> Office:
        at, server = self._chosen.get(office.id, (None, None))
        if at and self._now() - at < UNTIL_READ:
            return replace(office, connection=replace(office.connection, server=server))
        return office

    def _person(self, office: str, request: PullRequest) -> Person | None:
        """Aus einer Kopie des Projekts ist es ein anderer Branch, auch wenn er so heißt."""
        readings = self._readings()
        checkout = readings.checkouts.get(office)
        if checkout is None or request.foreign:
            return None
        here = [person for person in readings.people if person.office == office]
        return sitting_at(request.branch, checkout, here)


def _elsewhere(origin: Remote) -> Sentence:
    if origin.certain:
        return sentence("forge.only_there", server=origin.server)
    return sentence("forge.only_host", host=origin.host)
