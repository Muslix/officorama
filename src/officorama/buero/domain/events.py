"""Einmaliges, das die Seite vorspielt. Personen stehen darin mit ihrer Kennung aus dem Stand."""

from dataclasses import dataclass
from datetime import datetime
from hashlib import blake2b

USER = "du"
"""Absender, wenn der Nutzer selbst schreibt."""


@dataclass(frozen=True, slots=True)
class Message:
    office: str
    at: datetime
    sender: str
    recipient: str
    text: str
    enclosures: int = 0
    """Wie viel daran hängt. Nur was der Nutzer schreibt, kann sonst leer sein."""
    letter: str = ""
    """Ihre Kennung im Briefkasten, wenn der Nutzer sie im Büro schrieb."""

    @property
    def id(self) -> str:
        """Bei derselben Nachricht immer dieselbe. Protokolle geben ihnen keine gemeinsame."""
        parts = "\0".join(
            (self.at.isoformat(), self.sender, self.recipient, self.text, self.letter)
        )
        return blake2b(parts.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


@dataclass(frozen=True, slots=True)
class Arrival:
    office: str
    at: datetime
    person: str


@dataclass(frozen=True, slots=True)
class Departure:
    office: str
    at: datetime
    person: str


@dataclass(frozen=True, slots=True)
class TaskDone:
    office: str
    at: datetime
    person: str | None
    title: str


@dataclass(frozen=True, slots=True)
class MeetingBegins:
    """Ein neuer Rückblick steht da. Vorgespielt wird er auf der Seite, nur sie kennt das Ende."""

    office: str
    at: datetime


type Event = Message | Arrival | Departure | TaskDone | MeetingBegins
