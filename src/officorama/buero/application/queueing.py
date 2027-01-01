"""Führt Geprüftes von selbst zusammen, eine Karte nach der anderen (docs/spec.md, 3.4, und
docs/adr/0065-merge-schlange.md).

Das Zusammenführen selbst macht `joining.py`, genau wie nach einem Klick. Hier steht nur, wer dran
ist und was geschieht, wenn es nicht ging. Was dauern muss, steht am Board oder in der Liste der
Büros; hier liegt nur, was ein Neustart vergessen darf.
"""

import asyncio
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from officorama.board.application.landing import LandingCards
from officorama.board.domain.landing import Landing
from officorama.buero.application.dispatching import UNTIL_READ
from officorama.buero.application.joining import Joining, Queued, Run
from officorama.buero.domain.merging import OfficeMerging, Stop
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.queue import (
    SENT_BACK,
    STOPS,
    Queue,
    Running,
    Waiting,
    goes_back_to,
    stop_of,
    why_back,
)
from officorama.buero.domain.readings import Office
from officorama.buero.domain.state import Readings
from officorama.buero.ports.attachments import Attachments
from officorama.git.domain.merging import Merged, MergeError
from officorama.shared.language import Sentence, SpokenError, sentence, speaking

PAUSE = timedelta(minutes=5)
"""So lange wartet eine Karte, bei der es an etwas anderem lag, etwa am Netz."""
LOOK_AGAIN = timedelta(minutes=5)
"""Spätestens dann sieht es nach, auch wenn sich nichts gerührt hat."""


@dataclass(frozen=True, slots=True)
class _Row:
    landing: Landing
    branch: str | None
    missing: str | Sentence | None


@dataclass(frozen=True, slots=True)
class _Seen:
    """Wie die Schlange eines Büros beim letzten Nachsehen war."""

    facts: object
    at: datetime
    rows: tuple[_Row, ...]
    choice: OfficeMerging
    stop: Stop | None


class Queueing:
    """`tend` läuft nie zweimal zugleich. Alles andere geht aus jedem Thread."""

    def __init__(
        self,
        joining: Joining,
        cards: LandingCards,
        attachments: Attachments,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
        changed: Callable[[], None],
    ) -> None:
        self._joining = joining
        self._cards = cards
        self._attachments = attachments
        self._readings = readings
        self._now = now
        self._changed = changed
        """Damit Board und Büroliste gleich zeigen, was jetzt gilt."""
        self._seen: dict[str, _Seen] = {}
        self._chosen: dict[str, tuple[datetime, OfficeMerging]] = {}
        """Was eben gewählt wurde. Die Liste der Büros weiß es erst etwas später."""
        self._ended_here = Counter[str]()
        """Je Büro, wie viele zu Ende sind: Danach ist alles Gesehene alt."""
        self._paused: dict[tuple[str, int], tuple[datetime, str | Sentence]] = {}
        """Bis wann eine Karte wartet und warum."""

    def shown(self) -> Mapping[str, Queue]:
        """Je Büro, das von selbst zusammenführt oder in dem gerade etwas läuft."""
        queues = {
            office: Queue(
                on=True,
                stop=seen.stop,
                stopped_at=seen.choice.stopped_at,
                waiting=tuple(self._waiting(office, row) for row in seen.rows),
                lasted=self._joining.lasted(office),
            )
            for office, seen in list(self._seen.items())
        }
        for office, run in self._joining.all_running().items():
            queue = queues.get(office) or Queue(on=False, lasted=self._joining.lasted(office))
            running = Running(
                *(run.card, run.title, run.branch, run.course.stage, run.begun),
                alone=run.queued is not None,
            )
            waiting = tuple(each for each in queue.waiting if each.number != run.card)
            queues[office] = replace(queue, running=running, waiting=waiting)
        return queues

    async def tend(self) -> None:
        """Eine Runde. Scheitert es in einem Büro, kommen die anderen trotzdem dran."""
        readings = self._readings()
        here = [office for office in readings.offices if self._is_on(office, readings)]
        for gone in self._seen.keys() - {office.id for office in here}:
            del self._seen[gone]
        failed = await asyncio.gather(
            *(self._tend(office, readings) for office in here), return_exceptions=True
        )
        for error in failed:
            if error and not isinstance(error, UnknownOfficeError):
                raise error

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        """Wirkt sofort. Was schon läuft, geht zu Ende. Wirft wie `Attachments`."""
        new: list[OfficeMerging] = []

        def noted(before: Office) -> Office:
            after = change(before)
            new.append(after.merging)
            return after

        self._attachments.change(office, noted)
        self._chosen[office] = self._now(), new[-1]
        self._changed()

    def halt(self, office: str) -> None:
        """Der Knopf „Anhalten“."""
        self._stop(office, Stop.BY_HAND)

    def go_on(self, office: str) -> None:
        """Der Knopf „Weiter“. Danach darf jede sofort wieder dran."""
        for key in list(self._paused):
            if key[0] == office:
                self._paused.pop(key, None)
        self.change(office, lambda place: replace(place, merging=place.merging.going_on()))

    def _stop(self, office: str, stop: Stop, card: int | None = None) -> None:
        def stopped(place: Office) -> Office:
            merging = place.merging
            return replace(place, merging=merging.stopping(stop, card)) if merging.alone else place

        self.change(office, stopped)

    def _is_on(self, office: Office, readings: Readings) -> bool:
        """Ohne Git oder Board gibt es nichts zu tun."""
        return (
            self._choice(office).alone
            and office.found
            and office.id in readings.at_board
            and readings.checkouts.get(office.id) is not None
        )

    def _choice(self, office: Office) -> OfficeMerging:
        at, chosen = self._chosen.get(office.id, (None, office.merging))
        return chosen if at and self._now() - at < UNTIL_READ else office.merging

    def _goes(self, office: str) -> bool:
        """Ob jetzt noch etwas beginnen darf. Fragt alles neu: Vielleicht ist seit dem Nachsehen
        Feierabend."""
        readings = self._readings()
        return any(
            choice.alone and stop_of(place, choice, readings.people) is None
            for place in readings.offices
            if place.id == office
            for choice in (self._choice(place),)
        )

    async def _tend(self, office: Office, readings: Readings) -> None:
        choice = self._choice(office)
        stop = stop_of(office, choice, readings.people)
        seen = self._seen.get(office.id)
        facts = self._facts(office, readings, stop)
        if seen and seen.facts == facts and self._now() - seen.at < LOOK_AGAIN:
            seen = replace(seen, choice=choice, stop=stop)
        else:
            rows = await self._look(office, stop)
            seen = _Seen(facts, self._now(), rows, choice, stop)
        self._seen[office.id] = seen
        # Was eben gewählt wurde, steht vielleicht noch nicht in der Liste der Büros, und die fragt
        # auch, wer jetzt beginnt.
        if stop or choice != office.merging or self._joining.running(office.id):
            return
        for row in seen.rows:
            if self._waiting(office.id, row).missing is None:
                await self._begin(office, row.landing)
                return

    def _facts(self, office: Office, readings: Readings, stop: Stop | None) -> object:
        """Ändert sich daran nichts, wartet auch dieselbe Schlange. Nachzusehen fragt Git, und das
        soll im Leerlauf niemand merken."""
        board = readings.at_board[office.id]
        checkout = readings.checkouts[office.id]
        contact = readings.contacts.get(office.id)
        return (
            board.change,
            checkout and (checkout.repository.sign, checkout.repository.worktrees),
            [
                (person.id, person.condition, person.folder)
                for person in readings.people
                if person.office == office.id
            ],
            contact and contact.seen,
            stop,
            self._ended_here[office.id],
        )

    async def _look(self, office: Office, stop: Stop | None) -> tuple[_Row, ...]:
        found = await asyncio.to_thread(self._cards.look, office.id)
        if not stop and await self._come_back(office, found.returned):
            found = await asyncio.to_thread(self._cards.look, office.id)
        offers = await self._joining.offers(office.id, [each.number for each in found.waiting])
        rows: list[_Row] = []
        for landing in found.waiting:
            offer = offers.get(landing.number)
            if offer is None:
                continue  # Fertig ohne Branch, oder er ist schon im Hauptbranch.
            if landing.given_up:
                rows.append(_Row(landing, offer.branch, sentence("queue.by_hand")))
            elif offer.stale and not stop:
                why = sentence("queue.went_on", branch=offer.branch or "")
                await self._check_again(office, landing, speaking(office.language)(why))
            else:
                rows.append(_Row(landing, offer.branch, offer.missing))
        return tuple(rows)

    async def _come_back(self, office: Office, returned: tuple[Landing, ...]) -> bool:
        """Was der Baumeister zurückbrachte und sich dabei nicht änderte, muss niemand noch einmal
        prüfen."""
        some = False
        for landing in returned:
            branch = await self._joining.still_good(office.id, landing.number, landing.approved)
            if branch:
                why = speaking(office.language)(sentence("queue.still_good", branch=branch))
                some |= await asyncio.to_thread(self._cards.still_good, office.id, landing, why)
        if some:
            self._changed()
        return some

    async def _check_again(self, office: Office, landing: Landing, why: str) -> None:
        await asyncio.to_thread(self._cards.check_again, office.id, landing, why)
        self._changed()

    async def _begin(self, office: Office, landing: Landing) -> None:
        queued = Queued(
            wanted=lambda: self._goes(office.id),
            ended=lambda run, result: self._ended(office.id, landing, run, result),
        )
        try:
            await self._joining.begin(office.id, landing.number, unchecked=False, queued=queued)
        except SpokenError as error:
            # Kam ein Klick dazwischen oder soll es gerade nicht, liegt es nicht an der Karte.
            if self._joining.running(office.id) is None and self._goes(office.id):
                self._pause(office.id, landing, error)

    def _ended(self, office: str, landing: Landing, run: Run, result: Merged | MergeError) -> None:
        """Im Thread des Zusammenführens. Die Pause zuerst: Lässt sich der Rest nicht aufschreiben,
        versuchte es sonst gleich wieder dasselbe."""
        try:
            if isinstance(result, MergeError):
                self._pause(office, landing, result)
                if stop := STOPS.get(result.failure):
                    self._stop(office, stop, landing.number)
                    self._paused.pop((office, landing.number), None)
                elif result.failure in SENT_BACK:
                    self._send_back(office, landing, run, result)
                    self._paused.pop((office, landing.number), None)
        finally:
            if (office, landing.number) not in self._paused:
                self._drop(office, landing.number)
            self._ended_here[office] += 1

    def _drop(self, office: str, number: int) -> None:
        """Sie wartet nicht mehr. Sonst stünde sie bis zur nächsten Runde noch da."""
        if seen := self._seen.get(office):
            rows = tuple(row for row in seen.rows if row.landing.number != number)
            self._seen[office] = replace(seen, rows=rows)

    def _send_back(self, office: str, landing: Landing, run: Run, error: MergeError) -> None:
        readings = self._readings()
        place = next((each for each in readings.offices if each.id == office), None)
        if place is None:
            return
        to = goes_back_to(landing, crew_of(place, readings.teams.get(office)))
        why = why_back(landing, error, run.branch, run.main, speaking(place.language))
        self._cards.bounce(office, landing, why, to)

    def _pause(self, office: str, landing: Landing, error: SpokenError) -> None:
        self._paused[office, landing.number] = self._now() + PAUSE, error.why

    def _waiting(self, office: str, row: _Row) -> Waiting:
        until, why = self._paused.get((office, row.landing.number), (None, None))
        paused = why if until and self._now() < until else None
        missing = row.missing or paused
        return Waiting(row.landing.number, row.landing.title, row.branch, missing)
