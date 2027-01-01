"""Weiß, wie weit der Branch jeder Person vom Hauptbranch weg ist (docs/adr/0066)."""

import logging
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.catching_up import CatchUp, first_step
from officorama.buero.domain.catching_up import branch_in, branch_of, step_of
from officorama.buero.domain.commits import card_of_branch
from officorama.buero.domain.readings import Condition, Office, Person
from officorama.buero.domain.state import Readings
from officorama.buero.ports.branches import GitBook
from officorama.buero.ports.steps import StepNotes
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.drift import Drift
from officorama.git.domain.repository import Repository
from officorama.shared.language import Sentence, sentence

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Known:
    sign: tuple[str, frozenset[str]]
    """Bewegt sich kein Branch und sitzt jeder, wo er saß, fragt es Git nicht noch einmal."""
    asked: datetime
    drift: Drift | None
    """`None`: Es gibt keinen Hauptbranch, oder Git sagte es eben nicht."""


class Trailing:
    """`look` ruft immer derselbe Thread, den Rest jeder: Dort steht, was es zuletzt sah."""

    def __init__(
        self, book: GitBook, readings: Callable[[], Readings], notes: StepNotes | None
    ) -> None:
        self._book = book
        self._readings = readings
        self._notes = notes
        self._known: dict[str, _Known] = {}
        self._noted: dict[str, CatchUp | None] = {}
        """Was für den Einstieg jeder Person dasteht."""

    def look(self) -> None:
        readings = self._readings()
        known: dict[str, _Known] = {}
        for office in readings.offices:
            checkout = readings.checkouts.get(office.id)
            if checkout is None:
                continue
            here = (person for person in readings.people if person.office == office.id)
            branches = frozenset(filter(None, (branch_of(each, checkout) for each in here)))
            known[office.id] = self._asked(office, checkout.repository, branches)
        self._known = known
        self._note(readings)

    def drift(self, office: str) -> Drift | None:
        known = self._known.get(office)
        return known.drift if known else None

    def step(self, person: str) -> CatchUp | None:
        """Was sie vor ihrer nächsten Karte tun soll."""
        readings = self._readings()
        found = next((each for each in readings.people if each.id == person), None)
        return self._step(found, readings) if found else None

    def before(self, person: str, number: int) -> Sentence | None:
        """Was sie vor dieser Karte tun soll. Steht ihr eigener Ordner noch auf dem Branch einer
        anderen, soll sie dort weg, statt ihn aufzuholen: Sonst läge die neue Arbeit bei der alten
        Karte (docs/adr/0083)."""
        readings = self._readings()
        found = next((each for each in readings.people if each.id == person), None)
        if found is None:
            return None
        checkout = readings.checkouts.get(found.office)
        branch = branch_of(found, checkout) if checkout else None
        card = card_of_branch(branch) if branch else None
        if branch and card not in (None, number):
            return sentence(
                "dispatch.other_branch", branch=branch, card=str(card), number=str(number)
            )
        step = self._step(found, readings)
        return first_step(step) if step else None

    def foresee(self, office: Office, folder: str, person: str) -> None:
        """Gleich startet sie in diesem Ordner und liest als Erstes ihren Einstieg. Bis `look` sie
        sieht, wäre es zu spät. Scheitert es, startet sie trotzdem mit dem, was zuletzt dastand."""
        checkout = self._readings().checkouts.get(office.id)
        if self._notes is None or checkout is None:
            return
        branch, step = branch_in(folder, checkout), None
        try:
            if branch and (drift := self._book.drift(office, (branch,))):
                step = step_of(branch, drift, office.catching.after)
            self._notes.note(person, step)
        except (RepositoryError, OSError) as error:
            logger.info("Ob sie erst aufholen soll, steht nicht im Einstieg: %s", error)

    def _asked(self, office: Office, repository: Repository, branches: frozenset[str]) -> _Known:
        before, sign = self._known.get(office.id), (repository.sign, branches)
        if before and before.sign == sign and (before.drift or before.asked == repository.asked):
            return before
        try:
            drift = self._book.drift(office, branches)
        except RepositoryError as error:  # Mit der nächsten Runde von Git noch einmal.
            logger.info("Wie weit der Hauptbranch ist, sagt Git gerade nicht: %s", error)
            drift = None
        return _Known(sign, repository.asked, drift)

    def _step(self, person: Person, readings: Readings) -> CatchUp | None:
        office = next((each for each in readings.offices if each.id == person.office), None)
        checkout = readings.checkouts.get(person.office)
        drift = self.drift(person.office)
        if office is None or checkout is None or drift is None:
            return None
        branch = branch_of(person, checkout)
        return step_of(branch, drift, office.catching.after) if branch else None

    def _for_her_card(self, person: Person, readings: Readings) -> CatchUp | None:
        """Für den Einstieg. Gehört ihr Branch zu einer Karte, die sie nicht mehr hat, holt sie ihn
        nicht auf: Zur nächsten sagt ihr die Nachricht, dass sie dort weg soll (`before`)."""
        step, board = self._step(person, readings), readings.at_board.get(person.office)
        card = card_of_branch(step.branch) if step else None
        if card is None or board is None:
            return step
        hers = {each.number for each in board.held if each.by.id == person.id}
        hers |= {each.number for each in board.dispatch.out if each.to.id == person.id}
        return step if card in hers else None

    def _note(self, readings: Readings) -> None:
        if self._notes is None:
            return
        # Wer gegangen ist, liest nichts. Setzt der Nutzer sie fort, gilt, was `foresee` schrieb.
        # Sagt Git gerade nichts, bleibt stehen, was zuletzt galt.
        steps = {
            person.id: self._for_her_card(person, readings)
            for person in readings.people
            if person.condition is not Condition.AWAY and self.drift(person.office)
        }
        for person, step in steps.items():
            if person not in self._noted or self._noted[person] != step:
                with suppress(OSError):  # Die nächste Runde versucht es wieder.
                    self._notes.note(person, step)
                    self._noted[person] = step
        self._noted = {person: step for person, step in self._noted.items() if person in steps}
