"""Zurückblicken: ein Tag, eine Suche und was geschah, während der Nutzer weg war."""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime

from officorama.buero.domain.absence import Absence, absence
from officorama.buero.domain.commits import names_card
from officorama.buero.domain.marks import commits_of
from officorama.buero.domain.readings import Offices
from officorama.buero.domain.state import State
from officorama.buero.domain.texts import remembered
from officorama.buero.ports.daybook import Daybook
from officorama.verlauf.domain.days import Day, Findings
from officorama.verlauf.domain.recording import Mark


class Reviewing:
    """Alles darf `SourceError` werfen."""

    def __init__(
        self, daybook: Daybook, offices: Callable[[], Offices], state: Callable[[], State]
    ) -> None:
        self._daybook = daybook
        self._offices = offices
        self._state = state

    async def day(self, day: date) -> tuple[Offices, Day]:
        offices = self._offices()
        return offices, await asyncio.to_thread(self._daybook.day, offices, day)

    async def search(self, words: str) -> tuple[Offices, Findings]:
        offices = self._offices()
        return offices, await asyncio.to_thread(self._daybook.search, offices, words)

    async def commits(self, office: str, card: int) -> Findings:
        """Die Commits dieses Büros, die diese Karte vom Board nennen.

        Der Verlauf schreibt nur alle paar Sekunden mit. Die Seite fragt aber, sobald der Stand
        einen neuen Commit kennt: Was dort schon steht, gehört darum dazu.
        """
        here = tuple(each for each in self._offices() if each.id == office)
        found = await asyncio.to_thread(self._daybook.commits, here, card)
        written = {each.key for each in found.found if isinstance(each, Mark)}
        shown = [each for each in self._state().offices if each.office.id == office]
        fresh = {
            mark.key: mark
            for each in shown
            for mark in commits_of(each)
            if mark.key not in written and names_card(mark.text, card)
        }
        if not fresh:
            return found
        names = {member.person.id: member.person.name for each in shown for member in each.members}
        rows = sorted((*fresh.values(), *found.found), key=lambda each: each.at, reverse=True)
        return replace(found, found=tuple(rows), names={**found.names, **names})

    async def whole_message(self, message: str) -> str | None:
        """Der ganze Text einer Nachricht aus einem Tag oder einer Suche; `None`, wenn es ihn nicht
        mehr gibt. Wirft auch `OSError`, wenn das Protokoll gerade nicht zu lesen ist."""
        said = await asyncio.to_thread(self._daybook.message, self._offices(), message)
        if said is None:
            return None
        known = remembered(self._state(), said)
        return known if known else await asyncio.to_thread(self._daybook.whole, said)

    async def absence(self, since: datetime) -> Absence:
        offices = self._offices()
        news = await asyncio.to_thread(self._daybook.news, offices, since)
        spent = await asyncio.to_thread(self._daybook.spent, offices, since)
        return absence(self._state(), news, spent, since)
