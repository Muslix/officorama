"""Wen eine Sitzung mit `SendMessage` meint: Aus Name oder Adresse wird eine Sitzung."""

from collections.abc import Iterable

from officorama.sitzungen.domain.session import Session


class Contacts:
    """Merkt sich, wer unter welcher Adresse zu erreichen war.

    Die Adresse gilt nur, solange der Prozess lebt. Antwortet jemand auf eine ältere Nachricht,
    steht seine Adresse nicht mehr in der Sitzungsliste, sein Name aber vielleicht schon.
    """

    def __init__(self) -> None:
        self._names: dict[str, str] = {}

    def learn(self, address: str | None, name: str) -> None:
        if address and name:
            self._names[_address(address)] = name

    def name_of(self, to: str) -> str:
        """Der Name hinter einer Adresse. Kennen wir ihn nicht, bleibt es, wie es ist."""
        return self._names.get(_address(to), to)

    def recipient(self, to: str, sender: str, running: Iterable[Session]) -> str | None:
        """`None`, wenn alle, ein Helfer, niemand Bekanntes oder nicht genau eine gemeint ist."""
        others = [session for session in running if session.id != sender]
        address = _address(to)
        for session in others:
            if session.address and _address(session.address) == address:
                return session.id
        name = self.name_of(to).strip().casefold()
        # Dieselbe Sitzung kann in zwei Terminals offen sein und steht dann zweimal da.
        named = {session.id for session in others if session.name.strip().casefold() == name}
        return named.pop() if len(named) == 1 else None


def _address(address: str) -> str:
    """Windows unterscheidet bei Pipes nicht zwischen Groß- und Kleinschreibung."""
    return address.strip().removeprefix("uds:").casefold()
