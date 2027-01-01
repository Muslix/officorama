"""Ob ein Büro GitHub oder Forgejo fragen darf (docs/spec.md, 3.16)."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from officorama.git.domain.remote import Remote
from officorama.git.domain.requests import Broken, Seen


@dataclass(frozen=True, slots=True)
class OfficeConnection:
    server: str | None = None
    """Die Adresse, die der Nutzer beim Einschalten bestätigt hat; `None`, solange es aus ist."""
    tells: bool = True
    """Ob „Für dich“ davon erzählt."""


@dataclass(frozen=True, slots=True)
class Contact:
    """Was der Dienst zuletzt zu einem Büro sagte."""

    remote: Remote
    seen: Seen


type Contacts = Mapping[str, Contact]
"""Je Büro. Ob es noch verbunden ist, steht am Büro."""


def heard(connections: Mapping[str, OfficeConnection], contacts: Contacts) -> Contacts:
    """Nur was „Für dich“ erzählen darf: von Büros, die noch mit genau diesem Server verbunden
    sind."""
    return {
        office: contact
        for office, contact in contacts.items()
        if (connection := connections.get(office))
        and connection.tells
        and connection.server == contact.remote.server
    }


def broken_in(contacts: Contacts) -> Iterator[tuple[str, str, Broken]]:
    """Büro, Name des Hauptbranches und seit wann er rot ist."""
    for office, contact in contacts.items():
        if contact.seen.broken and contact.seen.desk:
            yield office, contact.seen.desk.branch or "", contact.seen.broken
