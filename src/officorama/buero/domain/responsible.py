"""Wen meint der Name einer Rolle?"""

import re
from collections.abc import Iterable
from functools import lru_cache

from officorama.buero.domain.readings import Condition, Person
from officorama.shared.roles import is_lead

_LISTED = re.compile(r"\s*[,;/+&]\s*")
"""Dazwischen darf ein Name selbst „und“ enthalten: „Leitung, Ton und Musik“."""
_BETWEEN = re.compile(r"\s*[,;/+&()]\s*(?:and\s+)?|\s+(?:und|and)\s+")
"""Auf Englisch steht vor dem letzten „and“ oft noch ein Komma."""


def is_meant(who: str, person: Person) -> bool:
    """Eine Rolle oder der Name einer Sitzung, auch mehrere: „Spiel, Grafik (Tester)“."""
    names = {name.casefold() for name in (person.role, person.name) if name}
    if person.relief and person.relieved:
        names.discard(person.relief.role.casefold())  # So heißt sie noch, gemeint ist die Neue.
    return not names.isdisjoint(_everybody_in(who))


@lru_cache(maxsize=256)
def _everybody_in(who: str) -> frozenset[str]:
    """Gemerkt, denn der Stand fragt zweimal je Sekunde für jeden Commit dasselbe."""
    text = who.casefold()
    return frozenset({text, *_LISTED.split(text), *_BETWEEN.split(text)})


def responsible(who: str, office: str, people: Iterable[Person]) -> Person | None:
    return next(
        (person for person in people if person.office == office and is_meant(who, person)), None
    )


def lead_of(office: str, people: Iterable[Person]) -> Person | None:
    """Die Leitung, wenn sie da ist; bei mehreren zuerst eine, der das Büro schreiben kann.

    Dieselbe Regel hat die Seite (`leaderOf` in `starting.mjs`).
    """
    leads = [
        person
        for person in people
        if person.office == office
        and is_lead(person.role)
        and person.condition is not Condition.AWAY
    ]
    return next((lead for lead in leads if lead.mailbox), leads[0] if leads else None)


def in_charge_for(person: Person, people: Iterable[Person]) -> Person | None:
    """Wer jetzt ihre Arbeit macht: sie selbst oder, ist sie abgelöst, die mit ihrer Rolle.

    `None`, solange die Neue noch nicht zu sehen ist.
    """
    if not person.relieved:
        return person
    return next(
        (
            each
            for each in people
            if each.office == person.office
            and each.role == person.own_role
            and each.condition is not Condition.AWAY
        ),
        None,
    )
