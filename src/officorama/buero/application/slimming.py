"""Die Ansicht „Schlanke Sitzungen“: was da ist, was gebraucht wurde und was an bleibt
(docs/spec.md, Abschnitt 8)."""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Offices, Teams
from officorama.buero.domain.slimming import OfficeSlim, Used, proposal, used
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.slimming import Slimmer
from officorama.steuerung.domain.slim import TOOLS, Extra


@dataclass(frozen=True, slots=True)
class Outlook:
    choice: OfficeSlim
    """Ausnahmen nur für Rollen, die es gibt."""
    there: frozenset[Extra]
    """Was eine Sitzung hier laden würde."""
    unreadable: tuple[str, ...]
    since: datetime | None
    """Seit wann gezählt ist; `None`, solange noch nicht alles gezählt ist."""
    usage: Mapping[Extra, Used]
    proposed: OfficeSlim | None
    """`None`, solange nichts gezählt ist: Ohne Zahlen wäre alles ungenutzt."""


class Slimming:
    def __init__(
        self,
        slimmer: Slimmer,
        attachments: Attachments,
        offices: Callable[[], Offices],
        teams: Callable[[], Teams],
        counted: Callable[[], bool],
        changed: Callable[[], None],
    ) -> None:
        """`counted`: Sind alle Protokolle gelesen? Vorher fehlt vielleicht, was gebraucht wird."""
        self._slimmer = slimmer
        self._attachments = attachments
        self._offices = offices
        self._teams = teams
        self._counted = counted
        self._changed = changed

    async def look(self, office: str) -> Outlook:
        return await asyncio.to_thread(self._look, office, self._counted())

    async def choose(self, office: str, choice: OfficeSlim) -> None:
        """Gilt ab dem nächsten Start. Wer schon läuft, behält, was er hat."""
        await asyncio.to_thread(
            self._attachments.change, office, lambda place: replace(place, slim=choice)
        )
        self._changed()

    def _look(self, office: str, counted: bool) -> Outlook:
        found = next((each for each in self._offices() if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        if not found.found:
            raise NoFolderError
        crew = crew_of(found, self._teams().get(office))
        names = [row.role for row in crew.rows]
        extras = {role: each for role, each in found.slim.roles.items() if role in names}
        choice = replace(found.slim, roles=extras)
        stock = self._slimmer.shelf.look(found.folder)
        there = stock.extras | TOOLS
        calls = self._slimmer.usage.calls(office) if counted else None
        if calls is None or not calls.sessions:
            return Outlook(choice, there, stock.unreadable, None, {}, None)
        roles = {
            session: former.role and crew.called(former.role)
            for session, former in self._slimmer.usage.known().items()
        }
        usage = used(there, calls.sessions, roles)
        proposed = proposal(usage, names)
        return Outlook(choice, there, stock.unreadable, calls.since, usage, proposed)
