"""Die Nachrichten des Feierabends: was schon da liegt und was sich noch zurückholen lässt."""

from contextlib import suppress

from officorama.buero.application.commands import Commands
from officorama.buero.domain.evening import Told
from officorama.buero.domain.readings import Person
from officorama.buero.ports.roles import UnknownPersonError
from officorama.steuerung.domain.post import (
    DeliveredError,
    NotSteerableError,
    UnknownLetterError,
)


def already_there(person: Person, told: Told) -> str | None:
    """Bricht das Programm nach dem Schreiben ab, liegt die Nachricht schon in ihrem
    Briefkasten."""
    since = told.said or told.asked
    found = (each.id for each in person.letters if each.text == told.text and each.written >= since)
    return next(found, None)


def recall(commands: Commands, person: Person, told: Told) -> bool:
    """Zieht zurück, was sie noch nicht gelesen hat. `False`, wenn sie es schon kennt."""
    letter = told.letter or already_there(person, told)
    if letter is None:
        return True
    with suppress(
        DeliveredError, UnknownLetterError, UnknownPersonError, NotSteerableError, OSError
    ):
        commands.withdraw(person.id, letter)
        return True
    return False
