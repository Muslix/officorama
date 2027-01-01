"""Die Quelle „Warnungen“ am echten PC: entsteht aus dem, was die anderen Quellen zuletzt lasen."""

from collections.abc import Callable, Collection, Mapping

from officorama.buero.application.lookout import Lookout
from officorama.buero.domain.beginnings import Grown
from officorama.buero.domain.connection import Contacts, heard
from officorama.buero.domain.overlaps import by_office
from officorama.buero.domain.readings import (
    Alerts,
    Checkouts,
    Limits,
    Offices,
    People,
    Safety,
    Usage,
)
from officorama.buero.domain.taking_along import FromBefore
from officorama.buero.ports.sources import Reading, SourceError
from officorama.diagnose.domain.trouble import Crash
from officorama.shared.language import sentence


class WatchedAlerts:
    name = "Warnungen"
    interval = 2.0

    def __init__(
        self,
        lookout: Lookout,
        people: Callable[[], People],
        usage: Callable[[], Usage | None],
        limits: Callable[[], Limits | None],
        offices: Callable[[], Offices],
        checkouts: Callable[[], Checkouts],
        safety: Callable[[], Safety | None] = lambda: None,
        grown: Callable[[], Mapping[str, tuple[Grown, ...]]] = dict,
        crash: Crash | None = None,
        contacts: Callable[[], Contacts] = dict,
        before: Callable[[], FromBefore] = FromBefore,
        waiting: Callable[[], Collection[str]] = tuple,
    ) -> None:
        self._lookout = lookout
        self._people = people
        self._usage = usage
        self._limits = limits
        self._offices = offices
        self._checkouts = checkouts
        self._safety = safety
        self._grown = grown
        self._crash = crash
        self._contacts = contacts
        self._before = before
        self._waiting = waiting

    def read(self) -> Reading[Alerts]:
        people, offices = self._people(), self._offices()
        overlaps = by_office(offices, self._checkouts(), people)
        connections = {office.id: office.connection for office in offices}
        try:
            alerts = self._lookout.look(
                people,
                self._usage(),
                self._limits(),
                overlaps,
                self._safety(),
                self._grown(),
                self._crash,
                heard(connections, self._contacts()),
                self._before(),
                self._waiting(),
            )
            return Reading(alerts)
        except OSError as error:
            raise SourceError(
                sentence("source.acknowledged", error=type(error).__name__)
            ) from error
