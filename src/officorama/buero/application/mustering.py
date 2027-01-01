"""Startet ein festes Team, einen nach dem anderen (docs/spec.md, Abschnitt 8; ADR 0039).

Der Ablauf steht nur im Speicher: Nach einem Neustart des Büros geht nichts von selbst weiter.
"""

import logging
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock

from officorama.buero.application.starting import Starting
from officorama.buero.domain.muster import Muster, Recruit, Turnout, muster_of
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Office, Offices, Teams
from officorama.buero.domain.squads import Squad, SquadRefusedError, found, with_names
from officorama.buero.domain.starting import (
    NoStartsError,
    RoleStartingError,
    RoleTakenError,
    SwitchingError,
    UnknownRoleError,
)
from officorama.shared.language import Sentence, sentence
from officorama.steuerung.domain.background import Trouble
from officorama.steuerung.domain.launch import (
    NetworkFolderError,
    NoClaudeError,
    StillRunningError,
    UnclearSessionsError,
    WindowOpenError,
)

logger = logging.getLogger(__name__)

_BECAUSE: Mapping[type[Exception], Sentence] = {
    UnknownRoleError: sentence("muster.no_role"),
    UnknownOfficeError: sentence("muster.no_folder"),
    NoFolderError: sentence("muster.no_folder"),
    StillRunningError: sentence("muster.still_running"),
    WindowOpenError: sentence("muster.window_open"),
    UnclearSessionsError: sentence("muster.unclear"),
    NoClaudeError: sentence("muster.no_claude"),
    NetworkFolderError: sentence("muster.network_folder"),
    SwitchingError: sentence("update.switching_now"),
    NoStartsError: sentence("muster.only_windows"),
    RoleTakenError: sentence("muster.role_taken"),
    RoleStartingError: sentence("muster.role_taken"),
}
AFTERWARDS: Mapping[Trouble, Sentence] = {
    Trouble.FAILED: sentence("terminal.failed"),
    Trouble.MISSING: sentence("terminal.missing"),
}
"""Woran ein Start im Hintergrund scheitert, wenn das Fenster schon bestellt ist."""


def reason_of(error: Exception) -> Sentence | None:
    """Warum ein Start nicht ging; `None`, wenn das niemand erwartet hat."""
    known = _BECAUSE.get(type(error))
    return sentence("muster.not_started") if known is None and isinstance(error, OSError) else known


def waited() -> datetime:
    """Zum Warten: Die Uhr der Vorführung ist schneller, und die des Rechners lässt sich stellen."""
    return datetime.fromtimestamp(time.monotonic(), UTC)


class SquadComingError(Exception):
    """In diesem Büro startet gerade schon ein Team."""


class Mustering:
    """`step` ruft immer nur einer zugleich, alles andere darf aus jedem Thread kommen."""

    def __init__(
        self,
        starting: Starting,
        offices: Callable[[], Offices],
        teams: Callable[[], Teams],
        now: Callable[[], datetime] = waited,
    ) -> None:
        self._starting = starting
        self._offices = offices
        self._teams = teams
        self._now = now
        self._lock = Lock()
        self._running: dict[str, Muster] = {}
        """Je Büro der letzte Start, solange er noch zu sehen ist."""

    def shown(self) -> Mapping[str, Muster]:
        return dict(self._running)

    @property
    def under_way(self) -> bool:
        return any(muster.runs for muster in tuple(self._running.values()))

    def begin(self, office: str, name: str, roles: Collection[str]) -> None:
        """Wirft `SquadComingError`, `SquadRefusedError`, `UnknownOfficeError`, `NoFolderError` oder
        `NoStartsError`; dann startet niemand."""
        place = self._starting.place(office)
        squad = found(with_names(place.squads, self._called(place)), name)
        self._bring(office, squad, roles)

    def bring(self, office: str, squad: Squad) -> None:
        """Alle aus einem Team, das nirgends gespeichert ist. Wirft, was auch `begin` wirft."""
        place = self._starting.place(office)
        [squad] = with_names((squad,), self._called(place))
        self._bring(office, squad, [member.role for member in squad.members])

    def _bring(self, office: str, squad: Squad, roles: Collection[str]) -> None:
        now = self._now()
        muster = muster_of(squad, roles, now)
        if not muster.recruits:
            raise SquadRefusedError(sentence("squad.nobody"))
        # Wer schon da ist, steht sofort so da und nicht erst, wenn er an der Reihe wäre.
        for each in muster.recruits:
            if self._starting.is_busy(office, each.role):
                muster = muster.turned(each.role, Turnout.ALREADY, now)
        with self._lock:
            self._refuse_second(office)
            self._running[office] = muster

    def cancel(self, office: str) -> None:
        """Wer schon startet, kommt noch. Alle anderen bleiben weg. Wirft `UnknownOfficeError`."""
        self._check(office)
        with self._lock:
            if muster := self._running.get(office):
                self._running[office] = muster.cancelled(self._now())

    def retry(self, office: str, role: str) -> None:
        """Noch einmal für jemanden, bei dem es nicht ging. Bei allen anderen geschieht nichts.
        Wirft `UnknownOfficeError`."""
        self._check(office)
        with self._lock:
            muster = self._running.get(office)
            if muster and any(
                each.role == role and each.turnout is Turnout.FAILED for each in muster.recruits
            ):
                self._running[office] = muster.turned(role, Turnout.WAITING, self._now())

    def dismiss(self, office: str) -> None:
        """Der Nutzer hat gesehen, wie es ausging. Wirft `SquadComingError` oder
        `UnknownOfficeError`."""
        self._check(office)
        with self._lock:
            self._refuse_second(office)
            self._running.pop(office, None)

    def step(self) -> None:
        """Wer hat sich gemeldet, und wer ist der Nächste? Wartet, bis dessen Fenster offen ist."""
        for office in tuple(self._running):
            if recruit := self._next(office):
                changed = self._start(office, recruit)
                with self._lock:
                    self._running[office] = self._running[office].with_recruit(changed)

    def _next(self, office: str) -> Recruit | None:
        now, here = self._now(), self._starting.reported(office)
        failed = {
            role: AFTERWARDS[trouble] for role, trouble in self._starting.failures(office).items()
        }
        is_open = self._is_open(office)
        with self._lock:
            # Eben hat der Nutzer vielleicht „Fertig“ gedrückt.
            muster = self._running.get(office)
            if muster is None:
                return None
            # `shown` wartet nicht auf uns: Was weitergeht, darf dort nie fehlen.
            muster = muster.seen(here, failed, now)
            if not is_open or muster.is_history(now):
                del self._running[office]
                return None
            recruit = muster.next
            if recruit:
                muster = muster.turned(recruit.role, Turnout.STARTING, now)
            self._running[office] = muster
            return recruit

    def _start(self, office: str, recruit: Recruit) -> Recruit:
        member, why, fresh = recruit.member, None, False
        try:
            fresh = self._starting.muster(office, member)
            turnout = Turnout.STARTING
        except RoleTakenError, RoleStartingError:
            turnout = Turnout.ALREADY
        except tuple(_BECAUSE) as error:
            turnout, why = Turnout.FAILED, _BECAUSE[type(error)]
        except Exception as error:  # Die anderen sollen trotzdem kommen.
            if not isinstance(error, OSError):
                logger.exception("Start im Team")
            turnout, why = Turnout.FAILED, sentence("muster.not_started")
        return replace(recruit, turnout=turnout, since=self._now(), why=why, fresh=fresh)

    def _is_open(self, office: str) -> bool:
        return any(each.id == office for each in self._offices())

    def _check(self, office: str) -> None:
        if not self._is_open(office):
            raise UnknownOfficeError

    def _refuse_second(self, office: str) -> None:
        muster = self._running.get(office)
        if muster and muster.runs:
            raise SquadComingError

    def _called(self, office: Office) -> Callable[[str], str]:
        return crew_of(office, self._teams().get(office.id)).called
