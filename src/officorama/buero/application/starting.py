"""Sitzungen starten und fortsetzen, von einem leeren Tisch oder der Karte aus (Spec 8)."""

from collections.abc import Callable, Collection, Mapping
from contextlib import AbstractContextManager, suppress
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from threading import Lock

from officorama.board.domain.actors import Actor
from officorama.buero.application.continuing import Continuing
from officorama.buero.domain.dispatching import has_given_up
from officorama.buero.domain.offers import Crew, Offer, crew_of
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError, name_of
from officorama.buero.domain.readings import (
    Condition,
    Office,
    Offices,
    People,
    Person,
    Teams,
)
from officorama.buero.domain.roles import GUESTS, built_in
from officorama.buero.domain.squads import SquadMember
from officorama.buero.domain.starting import (
    Earlier,
    NoStartsError,
    RoleStartingError,
    RoleTakenError,
    SwitchingError,
    UnknownSessionError,
    choices,
    first_task,
    is_taken,
    startable,
    taken,
)
from officorama.buero.domain.templates import fitting
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.starts import Starts
from officorama.buero.ports.terminals import TerminalRoom
from officorama.shared.language import Language
from officorama.steuerung.domain.background import Trouble
from officorama.steuerung.domain.launch import NoWindowError, StillRunningError, session_name
from officorama.steuerung.domain.models import ModelChoice

ON_THE_WAY = timedelta(seconds=30)
"""So lange nach dem Start ist jemand vielleicht noch nicht im Büro zu sehen."""


class Starting:
    """Aus jedem Thread."""

    def __init__(
        self,
        starts: Starts | None,
        offices: Callable[[], Offices],
        people: Callable[[], People],
        teams: Callable[[], Teams],
        now: Callable[[], datetime],
        terminals: TerminalRoom | None = None,
        foresee: Callable[[Office, str, str], None] = lambda _, __, ___: None,
        continuing: Continuing | None = None,
    ) -> None:
        """`foresee` erfährt vor jedem Start, wer gleich in welchem Ordner dieses Büros liest.
        `continuing` weiß, wer von selbst weitermacht; ohne wartet jeder auf den Nutzer."""
        self._starts = starts
        self._offices = offices
        self._people = people
        self._teams = teams
        self._now = now
        self._terminals = terminals
        self._foresee = foresee
        self._continuing = continuing or Continuing(None, people)
        self._lock = Lock()
        self._started: dict[tuple[str, str], datetime] = {}
        """Je Büro und Rolle, wann der Nutzer sie zuletzt gestartet hat."""
        self._failed: dict[tuple[str, str], datetime] = {}
        """Je Büro und Rolle der jüngste Start, der scheiterte. Er zählt auch noch, wenn der Nutzer
        das Fenster mit dem Fehler schon geschlossen hat."""
        self._apart: dict[str, tuple[str, str]] = {}
        """Je eigenem Ordner, in dem jemand begann, das Büro und die Rolle."""
        self._nameless: datetime | None = None
        """Der letzte Start ohne Rolle."""
        self._shut = False

    def earlier(self, office: str, role: str) -> tuple[Earlier, ...]:
        """Die neuesten beendeten Sitzungen dieser Rolle."""
        starts, place = self._place(office)
        crew = self._crew(place)
        role = startable(role, self._offers(place, role))
        names = crew.names
        before = (
            replace(each, role=each.role and names.get(each.role, each.role))
            for each in starts.earlier(place.folder, names)
        )
        return choices(before, role, starts.running())

    def start(
        self,
        office: str,
        role: str,
        resume: str | None = None,
        model: ModelChoice | None = None,
        *,
        anyway: bool = False,
        assignment: str = "",
    ) -> None:
        """`model` gilt nur für diesen Start, ohne gilt die Wahl der Rolle. `assignment` ist ihr
        erster Auftrag; wirft `TemplateRefusedError`, wenn er zu lang ist.

        `anyway`: Der Nutzer weiß, dass mit dieser Rolle schon jemand läuft.
        """
        _, place = self._place(office)
        role = startable(role, self._offers(place, role))
        model, task = model or place.models.of(role), fitting(assignment)
        # Wer ein Gespräch aussucht, will dort selbst weiterreden.
        self._launch(
            place, role, resume, model, anyway=anyway, assignment=task, goes_on=resume is None
        )

    def shut(self) -> bool:
        """Ab jetzt startet niemand mehr, denn gleich gilt eine andere Fassung des Programms.
        `False`, wenn vielleicht noch jemand auf dem Weg ist. Dann bleibt alles, wie es war."""
        with self._lock:
            # Wer ohne Rolle startete, ist nicht wiederzuerkennen: Da zählt nur die Zeit.
            nameless = self._nameless is not None and self._now() - self._nameless < ON_THE_WAY
            self._shut = not nameless and not any(
                self._is_coming(office, role) and role not in self.reported(office)
                for office, role in tuple(self._started)
            )
            return self._shut

    def open(self) -> None:
        self._shut = False

    def place(self, office: str) -> Office:
        """Wirft, was auch `start` wirft, wenn dort niemand starten kann."""
        return self._place(office)[1]

    def muster(self, office: str, member: SquadMember) -> bool:
        """Jemand aus einem festen Team. `True`, wenn sie neu beginnt, weil es ihr letztes Gespräch
        nicht mehr gibt. Wer schon da ist, startet nie ein zweites Mal."""
        _, place = self._place(office)
        role = startable(member.role, self._offers(place, member.role))
        model = member.model or place.models.of(role)
        last = self.earlier(office, role)[:1] if member.resume else ()
        for before in last:
            with suppress(UnknownSessionError):  # Eben war sie noch da.
                self._launch(place, role, before.id, model, assignment=member.task, goes_on=True)
                return False
        self._launch(
            place,
            role,
            None,
            model,
            assignment=member.task,
            relieves=member.relieves,
            goes_on=True,
        )
        return member.resume

    def resume(self, person: str, talk: str | None = None, *, anyway: bool = False) -> None:
        """Jemand, der gegangen ist, kommt mit demselben Gespräch zurück, oder mit `talk`, einem
        ihrer früheren."""
        found = self._person(person)
        if talk is not None and talk not in found.all_sessions:
            raise UnknownSessionError
        if found.condition is not Condition.AWAY:
            # In einem anderen Gespräch liefe sie sonst zweimal, mit derselben Rolle.
            raise StillRunningError
        _, place = self._place(found.office)
        # Auch eine ausgeblendete, und eine bekannte, die hier fehlt: Ihr Name ist fest.
        fixed = (role for language in Language for role in built_in(language))
        crew = self._crew(place).including([found.own_role or ""])
        safe = {*fixed, *GUESTS, *(offer.role for offer in crew.rows)}
        # Wer abgelöst ist, bekommt damit die alte Rolle zurück. Hat sie jemand, fragen wir nach.
        role = found.own_role if found.own_role in safe else None
        model = place.models.of(found.own_role)
        self._launch(place, role, talk or found.all_sessions[-1], model, anyway=anyway)

    def relieve(
        self,
        person: Person,
        role: str,
        folder: str | None,
        model: ModelChoice,
        without_role: AbstractContextManager[None],
        *,
        anyway: bool = False,
    ) -> None:
        """Eine frische Sitzung macht mit `role` für `person` weiter, ohne `folder` im Ordner des
        Büros. In `without_role` hat `person` die Rolle schon abgegeben."""
        starts, place = self._place(person.office)
        # Seit der Bitte kann der Nutzer sie umbenannt oder ausgeblendet haben.
        crew = self._crew(place)
        role = crew.called(role)
        role = startable(role, crew.including([role]).rows)
        with self._lock:
            self._refuse_when_shut()
            if not anyway:
                self._ask_first(place.id, role, besides=person.id)
            begun = self._now()
            with without_role:
                where = folder or place.folder
                starts.start(
                    place.id,
                    where,
                    model,
                    session_name(role, name_of(place.folder)),
                    role=role,
                    task=first_task(role, place.language),
                    relieves=(Actor(person.id, person.name, role),),
                    kept=place.slim.of(role),
                    foresee=partial(self._foresee, place, where),
                )
            self._started[place.id, role] = begun

    def ask_first(self, office: str, role: str, *, anyway: bool = False) -> None:
        """Wirft schon jetzt, was `start_apart` gleich würfe."""
        _, place = self._place(office)
        startable(role, self._offers(place, role))
        with self._lock:
            self._refuse_when_shut()
            if not anyway:
                self._ask_first(office, role)

    def start_apart(
        self,
        office: str,
        role: str,
        folder: str,
        assignment: str,
        begins: Callable[[str, str], None],
        *,
        anyway: bool = False,
    ) -> None:
        """Eine frische Sitzung in ihrem eigenen Ordner, mit diesem Auftrag. `begins` erfährt vor
        dem Start, wer kommt: ihre Kennung und ihren Namen. Wirft es, startet niemand."""
        starts, place = self._place(office)
        role = startable(role, self._offers(place, role))
        name, task = session_name(role, name_of(place.folder)), fitting(assignment)

        def foresee(person: str) -> None:
            self._foresee(place, folder, person)
            begins(person, name)

        with self._lock:
            self._refuse_when_shut()
            if not anyway:
                self._ask_first(office, role)
            begun = self._now()
            starts.start(
                office,
                folder,
                place.models.of(role),
                name,
                role=role,
                assignment=task,
                kept=place.slim.of(role),
                foresee=foresee,
            )
            self._started[office, role] = begun
            self._apart[folder] = office, role

    def used_folders(self) -> tuple[str, ...]:
        """Wo jemand sitzt oder gleich sitzen wird, auch wer noch an der Frage hängt, ob dem Ordner
        zu trauen ist."""
        here = (
            person.folder
            for person in self._people()
            if person.condition is not Condition.AWAY
            and not (person.terminal and has_given_up(person.terminal, self._now()))
        )
        begun = (folder for folder, who in tuple(self._apart.items()) if self._is_coming(*who))
        return tuple(filter(None, (*here, *begun, *self._waiting().values())))

    def is_waiting(self, person: str) -> bool:
        """Sie begann in einem gewöhnlichen Fenster, das noch offen ist, und meldete sich nie. Zu
        sehen ist sie darum nicht."""
        return person in self._waiting()

    def _waiting(self) -> Mapping[str, str]:
        # Vorher hat das Startskript sein Schloss vielleicht noch nicht, und wir nähmen es ihm.
        return self._starts.waiting(self._now() - ON_THE_WAY) if self._starts else {}

    def show(self, person: str) -> str | None:
        """Holt ihr Fenster nach vorn, auch ein verstecktes. Liefert den Namen des Reiters, wenn
        dort mehrere sind."""
        found = self._person(person)
        if found.terminal and self._terminals:
            self._terminals.show(found.terminal.id)
            return None
        if self._starts is None:
            raise NoStartsError
        return found.name if self._starts.show(found.all_sessions[-1]) else None

    def hide(self, person: str) -> None:
        """Wirft `NoWindowError`, wenn das Büro ihr Fenster nicht geöffnet hat."""
        found = self._person(person)
        if found.terminal is None or self._terminals is None:
            raise NoWindowError
        self._terminals.hide(found.terminal.id)

    def board_command(self, person: str) -> str:
        """Für jemanden, den der Nutzer selbst im Terminal gestartet hat. Siehe `Starts`."""
        found = self._person(person)
        if self._starts is None:
            raise NoStartsError
        session = found.all_sessions[-1]
        return self._starts.board_command(found.office, found.id, session, found.role)

    def _launch(
        self,
        office: Office,
        role: str | None,
        resume: str | None,
        model: ModelChoice,
        *,
        anyway: bool = False,
        assignment: str = "",
        relieves: Actor | None = None,
        goes_on: bool = False,
    ) -> None:
        """Ohne Rolle, mit der das Büro startet, behält die Sitzung ihren Namen. `goes_on`: Sie
        bekommt die Karten, die ihre Rolle hinterließ, und macht mit deren letzter Übergabe weiter,
        wenn sie keinen eigenen Auftrag hat."""
        starts, _ = self._place(office.id)
        # Zwei Klicks zugleich: Der zweite soll sehen, was der erste tat.
        with self._lock:
            self._refuse_when_shut()
            before = _earlier(resume, starts, office) if resume else None
            folder = before.folder if before else office.folder
            if role and not anyway:
                self._ask_first(office.id, role)
            left = None
            # Hat sie schon jemand, gehört ihm auch, was noch offen ist.
            if goes_on and role and not self.is_busy(office.id, role):
                left = self._continuing.left(office, [role]).get(role)
            before_her = {each.id: each for each in left.by} if left else {}
            if relieves and relieves.id not in self._continuing.here():
                before_her.setdefault(relieves.id, relieves)
            carries_on = left is not None and left.at is not None and not assignment
            # Wie der Ordner, nicht wie das Büro: Dessen Namen hat der Nutzer geschrieben.
            name = session_name(role, name_of(office.folder)) if role else None
            kept = office.slim.of(role)
            # Von vorher: Scheitert dieser Start, ist er daran als der jüngste zu erkennen.
            begun = self._now()
            starts.start(
                office.id,
                folder,
                model,
                name,
                resume,
                role,
                task=first_task(role, office.language) if carries_on and role else None,
                assignment=assignment,
                relieves=tuple(before_her.values()),
                kept=kept,
                foresee=partial(self._foresee, office, folder),
            )
            if role:
                self._started[office.id, role] = begun
            else:
                self._nameless = begun

    def is_busy(self, office: str, role: str) -> bool:
        """Jemand hat diese Rolle oder ist gleich da."""
        return is_taken(self._people(), office, role) or self._is_coming(office, role)

    def coming(self, office: str, roles: Collection[str]) -> frozenset[str]:
        """Mit welchen dieser Rollen eben jemand startete und vielleicht noch nicht zu sehen ist."""
        return frozenset(role for role in roles if self._is_coming(office, role))

    def reported(self, office: str) -> frozenset[str]:
        """Mit diesen Rollen ist jemand da. Wer sich nicht meldet, zählt noch nicht."""
        return taken(
            (each for each in self._people() if not (each.terminal and each.terminal.trouble)),
            office,
        )

    def failures(self, office: str) -> Mapping[str, Trouble]:
        """Bei diesen Rollen scheiterte der letzte Start, nachdem das Fenster schon bestellt war.
        Ein älterer zählt nicht, auch wenn sein Fenster noch offen ist."""
        found: dict[str, Trouble] = {}
        for person in self._people():
            role, terminal = person.role, person.terminal
            if person.office != office or not (role and terminal and terminal.trouble):
                continue
            started = self._last_start(office, role)
            if terminal.is_lost and (started is None or terminal.since >= started):
                self._failed[office, role] = terminal.since
                found[role] = terminal.trouble
        return found

    def _refuse_when_shut(self) -> None:
        if self._shut:
            raise SwitchingError

    def _ask_first(self, office: str, role: str, besides: str | None = None) -> None:
        if is_taken((each for each in self._people() if each.id != besides), office, role):
            raise RoleTakenError
        if self._is_coming(office, role):
            raise RoleStartingError

    def _is_coming(self, office: str, role: str) -> bool:
        started = self._last_start(office, role)
        if started is None or self._now() - started >= ON_THE_WAY or role in self.failures(office):
            return False
        failed = self._failed.get((office, role))
        return failed is None or failed < started

    def _last_start(self, office: str, role: str) -> datetime | None:
        # Nach einem Neustart des Büros weiß es nur noch die Quelle.
        started = self._started.get((office, role))
        if started is None and self._starts:
            started = self._starts.expected(office, role)
        return started

    def _crew(self, office: Office) -> Crew:
        return crew_of(office, self._teams().get(office.id))

    def _offers(self, office: Office, wanted: str) -> tuple[Offer, ...]:
        """`wanted` darf auch eine sein, die das Büro kennt und hier nicht vorschlägt: So machen
        die von gestern weiter, und feste Teams und Vorlagen gelten noch."""
        crew = self._crew(office).including([wanted])
        return crew.offers(taken(self._people(), office.id))

    def _place(self, office: str) -> tuple[Starts, Office]:
        if self._starts is None:
            raise NoStartsError
        place = next((each for each in self._offices() if each.id == office), None)
        if place is None:
            raise UnknownOfficeError
        if not place.found:
            raise NoFolderError
        return self._starts, place

    def _person(self, person: str) -> Person:
        found = next((each for each in self._people() if each.id == person), None)
        if found is None:
            raise UnknownPersonError
        return found


def _earlier(session: str, starts: Starts, office: Office) -> Earlier:
    """Eine Kennung gilt nur, wenn ihr Protokoll in diesem Büro liegt."""
    found = next((each for each in starts.earlier(office.folder) if each.id == session), None)
    if found is None:
        raise UnknownSessionError
    return found
