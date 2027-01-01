"""Feste Teams zusammenstellen und vorher sagen, was sie brauchen (docs/spec.md, Abschnitt 8)."""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from officorama.board.domain.handing_over import Left
from officorama.buero.application.continuing import Continuing
from officorama.buero.application.starting import Starting
from officorama.buero.domain.needs import Needs
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Office, Offices, Teams
from officorama.buero.domain.squads import (
    Squad,
    Squads,
    found,
    kept,
    preferred,
    with_names,
    without,
)
from officorama.buero.domain.starting import Earlier, UnknownRoleError
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.daybook import Daybook
from officorama.buero.ports.sources import SourceError
from officorama.steuerung.domain.launch import UnclearSessionsError

MEASURED = timedelta(days=7)
"""Aus so vielen Tagen stammt, was eine Rolle an Arbeitsspeicher braucht."""


@dataclass(frozen=True, slots=True)
class Outlook:
    needs: Needs
    talks: Mapping[str, Earlier] | None
    """Je Rolle das Gespräch, mit dem sie weitermachen würde. Fehlt sie, gibt es keines; `None`,
    wenn gerade nicht sicher ist, welche Sitzungen laufen."""
    left: Mapping[str, Left] = field(default_factory=dict[str, Left])
    """Je Rolle, was sie von den Sitzungen davor übernimmt."""


class Squadding:
    """Aus jedem Thread. Geprüft wird beim Speichern, unter dessen Sperre."""

    def __init__(
        self,
        attachments: Attachments,
        daybook: Daybook | None,
        starting: Starting,
        continuing: Continuing,
        offices: Callable[[], Offices],
        teams: Callable[[], Teams],
        now: Callable[[], datetime],
        changed: Callable[[], None],
    ) -> None:
        self._attachments = attachments
        self._daybook = daybook
        self._starting = starting
        self._continuing = continuing
        self._offices = offices
        self._teams = teams
        self._now = now
        self._changed = changed

    def save(self, office: str, squad: Squad, before: str | None = None) -> None:
        """`before`: So heißt es bisher. Ohne ist es ein neues."""
        self._change(office, lambda squads: kept(squads, squad, before))

    def remove(self, office: str, name: str) -> None:
        self._change(office, lambda squads: without(squads, name))

    def prefer(self, office: str, name: str) -> None:
        self._change(office, lambda squads: preferred(squads, name))

    def copy(self, office: str, name: str, to: str) -> None:
        """Rollen, die es dort nicht gibt, gehen mit: Die Oberfläche bietet sie dort an."""
        squad = found(self._squads(self._place(office)), name)
        self._change(to, lambda squads: kept(squads, squad))

    def outlook(self, office: str) -> Outlook:
        """Wirft, was auch der Start wirft, wenn dort niemand starten kann."""
        place = self._starting.place(office)
        roles = self._roles(place)
        left = self._continuing.left(place, roles)
        return Outlook(self._needs(place), self._talks(place, roles), left)

    def _needs(self, office: Office) -> Needs:
        if self._daybook is None:
            return Needs()
        try:
            return self._daybook.needs(office, self._now() - MEASURED)
        except SourceError:
            return Needs()  # Starten geht auch, ohne es vorher zu wissen.

    def _roles(self, office: Office) -> Collection[str]:
        """Alle, die ein Team haben kann."""
        roles = {member.role for squad in self._squads(office) for member in squad.members}
        crew = crew_of(office, self._teams().get(office.id))
        return {*roles, *(offer.role for offer in crew.offers())}

    def _talks(self, office: Office, roles: Collection[str]) -> Mapping[str, Earlier] | None:
        talks: dict[str, Earlier] = {}
        for role in roles:
            try:
                for each in self._starting.earlier(office.id, role)[:1]:
                    talks[role] = each
            except UnknownRoleError:
                continue
            except UnclearSessionsError:
                return None
        return talks

    def _change(self, office: str, change: Callable[[Squads], Squads]) -> None:
        def changed(place: Office) -> Office:
            return replace(place, squads=change(self._squads(place)))

        self._attachments.change(office, changed)
        self._changed()

    def _squads(self, office: Office) -> Squads:
        return with_names(office.squads, crew_of(office, self._teams().get(office.id)).called)

    def _place(self, office: str) -> Office:
        place = next((each for each in self._offices() if each.id == office), None)
        if place is None:
            raise UnknownOfficeError
        return place
