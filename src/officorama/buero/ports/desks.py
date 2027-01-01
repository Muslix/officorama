"""Woher Pull Requests und Prüfungen kommen."""

from typing import Protocol

from officorama.buero.domain.connection import Contacts
from officorama.buero.domain.readings import Office
from officorama.git.domain.remote import Remote
from officorama.git.domain.requests import Seen


class DeskBook(Protocol):
    def remote(self, office: Office) -> Remote | None:
        """Wohin `origin` zeigt; `None`, wenn dort kein Server steht. Wirft `RepositoryError`."""
        ...

    def look(self, office: str, remote: Remote, *, fresh: bool = False) -> Seen:
        """Fragt den Dienst, wenn das Letzte zu alt ist oder `fresh` es verlangt, und wartet
        darauf."""
        ...

    def forget(self, office: str) -> None:
        """`latest` nennt dieses Büro erst wieder, wenn `look` danach fragt."""
        ...

    def latest(self) -> Contacts:
        """Was zuletzt bekannt war. Fragt niemanden."""
        ...

    def has_token(self, server: str) -> bool:
        """Dies und die beiden darunter werfen `KeyringError`."""
        ...

    def sign_in(self, server: str, token: str) -> None: ...

    def sign_out(self, server: str) -> None: ...
