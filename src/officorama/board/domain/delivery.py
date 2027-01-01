"""Wo die Antwort des Nutzers gerade ist (docs/adr/0071-antworten-zustellen.md).

Sie steht an der Frage selbst. Jeder Schritt ist eine Funktion: Passt er nicht mehr, weil inzwischen
jemand anderes schneller war, liefert sie dasselbe zurück, und es geschieht nichts.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor


class Stand(StrEnum):
    """Die Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    WAITING = "wartet"
    """Am Board: Wer sie braucht, ist gerade nicht da."""
    UNDERWAY = "unterwegs"
    """Vergeben, aber noch nicht im Briefkasten. Steht nur einen Augenblick so da."""
    SENT = "zugestellt"
    BLOCKED = "nicht_zustellbar"
    """Wer sie braucht, ist da, und das Büro kann ihm nicht schreiben."""
    DROPPED = "nur_am_board"
    """Der Nutzer zog die Nachricht zurück oder kümmert sich selbst."""


@dataclass(frozen=True, slots=True)
class Delivery:
    stand: Stand = Stand.WAITING
    to: Actor | None = None
    at: datetime | None = None
    mailbox: str = ""
    letter: str = ""
    """Kennung der Nachricht in diesem Briefkasten, solange sie noch niemand gelesen hat."""
    read: bool = False
    told: bool = False
    """Wer für andere gefragt hat, weiß Bescheid, oder es gibt niemanden, dem es zu sagen wäre."""

    @property
    def is_free(self) -> bool:
        """Sie ist noch bei niemandem."""
        return self.stand in (Stand.WAITING, Stand.BLOCKED)

    @property
    def is_over(self) -> bool:
        return self.told and (self.read or self.stand is Stand.DROPPED)


def reserved(now: Delivery, to: Actor, at: datetime) -> Delivery:
    return replace(now, stand=Stand.UNDERWAY, to=to, at=at) if now.is_free else now


def sent(now: Delivery, mailbox: str, letter: str) -> Delivery:
    if now.stand is not Stand.UNDERWAY:
        return now
    return replace(now, stand=Stand.SENT, mailbox=mailbox, letter=letter)


def seen(now: Delivery) -> Delivery:
    return replace(now, read=True) if now.stand is Stand.SENT else now


def received(now: Delivery, to: Actor, at: datetime) -> Delivery:
    """Er hat selbst am Board nachgesehen."""
    return replace(now, stand=Stand.SENT, to=to, at=at, read=True) if now.is_free else now


def back(now: Delivery) -> Delivery:
    """Sie kam bei niemandem an und wartet wieder."""
    if now.read or now.stand in (Stand.WAITING, Stand.DROPPED):
        return now
    return Delivery(told=now.told)


def blocked(now: Delivery, by: Actor) -> Delivery:
    if now.stand is Stand.SENT or now.stand is Stand.DROPPED:
        return now
    return Delivery(Stand.BLOCKED, by, told=now.told)


def dropped(now: Delivery) -> Delivery:
    return now if now.read else replace(now, stand=Stand.DROPPED)


def told(now: Delivery) -> Delivery:
    return replace(now, told=True)
