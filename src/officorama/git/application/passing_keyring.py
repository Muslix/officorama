"""Tokens nur im Arbeitsspeicher: für die Entwicklung unter Linux und für die Vorführung."""

from officorama.git.ports.forge import Keyring


class PassingKeyring(Keyring):
    def __init__(self) -> None:
        self._tokens: dict[str, str] = {}

    def read(self, server: str) -> str | None:
        return self._tokens.get(server)

    def keep(self, server: str, token: str) -> None:
        self._tokens[server] = token

    def forget(self, server: str) -> None:
        self._tokens.pop(server, None)
