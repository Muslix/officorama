"""Übergeben und mit einer frischen Sitzung weitermachen, jeder Schritt auf Knopfdruck (Spec 8)."""

from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import datetime
from threading import Lock

from officorama.buero.application.commands import Commands
from officorama.buero.application.starting import Starting
from officorama.buero.domain.readings import Relief
from officorama.buero.domain.relieving import (
    AlreadyAskedError,
    AlreadyRelievedError,
    NotAskedError,
    NotReadyError,
    NotRelievableError,
    Stage,
    is_relievable,
)
from officorama.buero.domain.state import Member, OfficeState, State
from officorama.buero.ports.reliefs import Reliefs
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import sentence
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.post import DeliveredError, NotSteerableError, UnknownLetterError


class Relieving:
    """Aus jedem Thread. Der Stand hinkt bis zu einer Sekunde nach, darum zählt für das, was schon
    geschehen ist, nur `reliefs`."""

    def __init__(
        self,
        reliefs: Reliefs,
        commands: Commands,
        starting: Starting,
        state: Callable[[], State],
        now: Callable[[], datetime],
    ) -> None:
        self._reliefs = reliefs
        self._commands = commands
        self._starting = starting
        self._state = state
        self._now = now
        self._lock = Lock()
        """Zwei Klicks zugleich: Der zweite soll sehen, was der erste tat."""

    def ask(self, person: str, text: str, enclosures: Sequence[str] = ()) -> None:
        """Bittet sie, ihre Übergabe zu schreiben. Mehr geschieht nicht."""
        with self._lock:
            if self._reliefs.relief(person):
                raise AlreadyAskedError
            office, member = self._find(person)
            role = member.person.role
            if role is None or not is_relievable(
                member.person, member.handover, [role.offer for role in office.roles]
            ):
                raise NotRelievableError
            letter = self._commands.write(person, text, enclosures)
            try:
                self._reliefs.note_relief(person, Relief(self._now(), letter, role))
            except Exception:
                self._take_back(person, letter)
                raise

    def cancel(self, person: str) -> None:
        """Was sie schon gelesen hat, macht sie trotzdem. Die Rolle behält sie."""
        with self._lock:
            relief = self._reliefs.relief(person)
            if relief is None:
                return
            if relief.relieved:
                raise AlreadyRelievedError
            self._reliefs.note_relief(person, None)
            self._take_back(person, relief.letter)

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog eine Nachricht zurück. War es die Bitte, ist auch sie zurückgenommen."""
        with self._lock:
            relief = self._reliefs.relief(person)
            if relief and relief.letter == letter:
                self._reliefs.note_relief(person, None)

    def start(self, person: str, model: ModelChoice | None = None, *, anyway: bool = False) -> None:
        """Startet die frische Sitzung. `person` läuft weiter, aber ohne Rolle.

        Ohne `model` startet sie mit dem, womit `person` läuft.
        """
        with self._lock:
            relief = self._reliefs.relief(person)
            if relief is None:
                raise NotAskedError
            if relief.relieved:
                raise AlreadyRelievedError
            _, member = self._find(person)
            progress = member.relief
            if progress is None or progress.stage is not Stage.READY:
                missing = progress.missing if progress else ()
                raise NotReadyError(next(iter(missing), sentence("relief.not_ready")))
            self._starting.relieve(
                member.person,
                relief.role,
                progress.folder,
                model or progress.model,
                self._without_role(person, relief),
                anyway=anyway,
            )

    @contextmanager
    def _without_role(self, person: str, relief: Relief) -> Generator[None]:
        """Erst gibt sie die Rolle ab, dann startet die Neue: So haben sie nie beide.

        Startet niemand, bekommt sie sie zurück.
        """
        self._reliefs.note_relief(person, replace(relief, relieved=self._now()))
        try:
            yield
        except Exception:
            with suppress(OSError, UnknownPersonError):
                self._reliefs.note_relief(person, relief)
            raise

    def _take_back(self, person: str, letter: str) -> None:
        """Kam sie schon an oder ist die Sitzung zu Ende, gibt es nichts zurückzunehmen."""
        with suppress(
            DeliveredError, UnknownLetterError, NotSteerableError, UnknownPersonError, OSError
        ):
            self._commands.withdraw(person, letter)

    def _find(self, person: str) -> tuple[OfficeState, Member]:
        for office in self._state().offices:
            for member in office.members:
                if member.person.id == person:
                    return office, member
        raise UnknownPersonError
