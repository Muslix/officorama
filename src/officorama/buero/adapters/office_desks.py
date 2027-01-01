"""Pull Requests und Prüfungen je Büro: verbindet, was `origin` sagt, mit dem Dienst dort."""

from collections.abc import Callable

from officorama.buero.domain.connection import Contact, Contacts
from officorama.buero.domain.readings import Office
from officorama.buero.ports.desks import DeskBook
from officorama.git.application.desks import Desks
from officorama.git.domain.remote import Remote, remote_of
from officorama.git.domain.requests import Seen


class OfficeDesks(DeskBook):
    def __init__(self, desks: Desks, origin: Callable[[Office], str | None]) -> None:
        self._desks = desks
        self._origin = origin
        self._remotes: dict[str, Remote] = {}
        """Je Büro, wonach zuletzt gefragt wurde."""

    def remote(self, office: Office) -> Remote | None:
        origin = self._origin(office)
        return remote_of(origin) if origin else None

    def look(self, office: str, remote: Remote, *, fresh: bool = False) -> Seen:
        seen = self._desks.look(remote, fresh=fresh)
        self._remotes[office] = remote
        return seen

    def forget(self, office: str) -> None:
        self._remotes.pop(office, None)

    def latest(self) -> Contacts:
        return {
            office: Contact(remote, self._desks.latest(remote))
            for office, remote in tuple(self._remotes.items())
        }

    def has_token(self, server: str) -> bool:
        return self._desks.has_token(server)

    def sign_in(self, server: str, token: str) -> None:
        self._desks.sign_in(server, token)

    def sign_out(self, server: str) -> None:
        self._desks.sign_out(server)
