"""Was GitHub und Forgejo über ein Projekt sagen, und womit das Büro sich dort anmeldet."""

from typing import Protocol

from officorama.git.domain.remote import Remote
from officorama.git.domain.requests import Desk


class Forge(Protocol):
    """Liest nur. Führt nie zusammen, gibt nichts frei und kommentiert nicht."""

    def look(self, remote: Remote) -> Desk:
        """Wartet auf das Netz, höchstens so lange wie erlaubt. Wirft `ForgeError`."""
        ...


class Keyring(Protocol):
    """Je Server ein Token. Alle drei werfen `KeyringError`, nie mit dem Token darin."""

    def read(self, server: str) -> str | None: ...

    def keep(self, server: str, token: str) -> None: ...

    def forget(self, server: str) -> None: ...
