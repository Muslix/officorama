"""Tokens unter dem neuen Namen des Programms, und die von früher gelten weiter (ADR 0085)."""

from officorama.git.ports.forge import Keyring


class RenamedKeyring(Keyring):
    def __init__(self, new: Keyring, before: Keyring) -> None:
        self._new = new
        self._before = before

    def read(self, server: str) -> str | None:
        token = self._new.read(server)
        return self._before.read(server) if token is None else token

    def keep(self, server: str, token: str) -> None:
        """Der alte Eintrag bleibt liegen: Mit ihm meldet sich die vorige Fassung an, wenn der
        Nutzer zurückgeht."""
        self._new.keep(server, token)

    def forget(self, server: str) -> None:
        # Den alten zuerst: Bricht es dazwischen ab, gilt weiter der neue und nicht wieder der alte.
        self._before.forget(server)
        self._new.forget(server)
