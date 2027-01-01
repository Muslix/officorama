"""Wer ist wer: Aus Kennungen, Namen und Adressen wird der Name, der im Bericht steht."""

from collections import defaultdict
from collections.abc import Iterable, Mapping

from officorama.sitzungen.domain.session import Session, name_without

EVERYONE = "*"
ALL = "alle"
"""So heißt im Bericht, wem eine Nachricht an `EVERYONE` galt."""
_ADDRESS = "uds:"
UNKNOWN = "unbekannt"
"""Beide Namen übersetzt erst der Bericht."""


class Directory:
    def __init__(self, sessions: Iterable[Session] = ()) -> None:
        self._registered: dict[str, str] = {}
        self._chosen: dict[str, str] = {}
        self._made: dict[str, str] = {}
        self._heard: dict[str, str] = {}
        self._addressed: dict[str, str] = {}
        self._addresses: dict[str, str] = {}
        """Adresse zu Kennung."""
        self._names_of_addresses: dict[str, str] = {}
        for session in sessions:
            if not session.unnamed:
                self._registered[session.id] = session.name
            if session.address:
                self._addresses[plain(session.address)] = session.id

    def titled(self, session: str, title: str, chosen: bool) -> None:
        (self._chosen if chosen else self._made)[session] = title

    def heard(self, session: str, name: str) -> None:
        """Unter diesem Namen hat sie geschrieben."""
        self._heard[session] = name

    def addressed(self, session: str, to: str) -> None:
        """So schrieb ihr jemand. Nach `/clear` steht in der Liste nur noch ihre Nachfolgerin."""
        if to != EVERYONE and (name := self._name_behind(to)) != UNKNOWN:
            self._addressed[session] = name

    def learn_address(self, address: str, name: str) -> None:
        if address and name:
            self._names_of_addresses[plain(address)] = name

    def name(self, session: str) -> str:
        for names in (self._registered, self._chosen, self._heard, self._addressed, self._made):
            if name := names.get(session):
                return name
        return name_without(session)

    def meant(self, to: str) -> str | None:
        """Die Kennung hinter `to`; `None`, wenn sie unbekannt ist oder mehrere so heißen."""
        if session := self._addresses.get(plain(to)):
            return session
        named = self._by_name().get(plain(self._names_of_addresses.get(plain(to), to)), set())
        return next(iter(named)) if len(named) == 1 else None

    def recipient(self, to: str) -> str:
        """Der Name für den Bericht, wenn die Nachricht bei niemandem im Protokoll steht."""
        if to == EVERYONE:
            return ALL
        session = self.meant(to)
        return self.name(session) if session else self._name_behind(to)

    def _name_behind(self, to: str) -> str:
        if session := self._addresses.get(plain(to)):
            return self.name(session)
        if name := self._names_of_addresses.get(plain(to)):
            return name
        return UNKNOWN if not to or to.startswith(_ADDRESS) or "\\" in to else to

    def _by_name(self) -> Mapping[str, set[str]]:
        found: defaultdict[str, set[str]] = defaultdict(set)
        for names in (self._registered, self._chosen, self._heard):
            for session, name in names.items():
                found[plain(name)].add(session)
        return found


def plain(name: str) -> str:
    """Namen und Adressen, wie wir sie vergleichen."""
    return name.strip().removeprefix(_ADDRESS).casefold()
