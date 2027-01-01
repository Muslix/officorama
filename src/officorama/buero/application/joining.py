"""Führt den Branch einer geprüften Karte zusammen, wenn der Nutzer es will (ADR 0063)."""

import asyncio
import logging
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from threading import Lock, Thread

from officorama.board.application.board import Board, CardDetail
from officorama.board.domain.actors import THE_OFFICE, USER, Actor
from officorama.board.domain.card import Column
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.buero.application.branching import Branching
from officorama.buero.application.connecting import Connecting
from officorama.buero.domain.branches import BranchRow, GitView
from officorama.buero.domain.commits import is_busy, seated
from officorama.buero.domain.merging import approved_by, merged_with
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Office, Person
from officorama.buero.domain.state import Readings
from officorama.buero.ports.merging import Merger
from officorama.git.application.merging import Course
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.merging import Failure, Landing, Merged, MergeError, Wanted
from officorama.shared.language import Sentence, SpokenError, sentence, speaking

logger = logging.getLogger(__name__)

_FAREWELL = 10.0
"""So viele Sekunden wartet das Beenden darauf, dass aufgeräumt ist."""


class NotReadyError(SpokenError):
    """So geht es gerade nicht."""


class UncheckedError(SpokenError):
    """Es gibt keinen Prüfbefehl. Will der Nutzer es trotzdem, geht es."""


@dataclass(frozen=True, slots=True)
class Queued:
    """Womit die Schlange beginnt, statt eines Klicks (ADR 0065)."""

    wanted: Callable[[], bool]
    """Gefragt wird unmittelbar vor dem Beginn: Vielleicht ist sie eben ausgeschaltet worden."""
    ended: Callable[[Run, Merged | MergeError], None]
    """Erfährt das Ergebnis im Thread des Zusammenführens, bevor das nächste beginnen kann.
    Endet das Programm mittendrin, erfährt sie nichts."""


@dataclass(slots=True)
class Run:
    """Ein Zusammenführen, das läuft oder das letzte zu dieser Karte war."""

    card: int
    title: str
    branch: str
    main: str
    course: Course
    begun: datetime
    queued: Queued | None = None
    """`None`: Der Nutzer hat geklickt."""
    result: Merged | MergeError | None = None
    """`None`, solange es läuft."""


@dataclass(frozen=True, slots=True)
class Offer:
    """Was an einer Karte übers Zusammenführen zu sagen ist."""

    branch: str | None = None
    """Ihr Branch, wenn er eindeutig ist."""
    tip: str | None = None
    """Der Commit, an dem er endet."""
    missing: Sentence | None = None
    """Was noch fehlt; `None`: Es kann losgehen, wenn es einen Branch gibt."""
    page: str | None = None
    """Wo der Pull Request offen ist oder sich öffnen lässt."""
    commit: str | None = None
    """Damit ist sie zusammengeführt."""
    check: str = ""
    run: Run | None = None
    stale: bool = False
    """Es fehlt nur ein neues „gut“: In den Branch kam nach dem alten noch etwas, und das ist
    committet und gepusht."""
    main: str = "main"  # kein Text: So heißt der Branch.
    """Wie der Hauptbranch heißt."""


@dataclass(slots=True)
class _Checking:
    """Vor dem Push: ob die Karte ihr „gut“ noch hat."""

    board: Board
    office: str
    card: int
    approved: datetime

    def __call__(self) -> bool:
        try:
            detail = self.board.card(self.office, self.card)
        except BoardError:
            return False
        approval = approved_by(detail.entries)
        done = detail.card.column is Column.DONE and not detail.card.hidden
        return done and approval is not None and approval.at == self.approved


class Joining:
    def __init__(
        self,
        merger: Merger,
        board: Board,
        branching: Branching,
        connecting: Connecting | None,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
        changed: Callable[[], None],
    ) -> None:
        self._merger = merger
        self._board = board
        self._branching = branching
        self._connecting = connecting
        self._readings = readings
        self._now = now
        self._changed = changed
        """Damit Board und Wand es gleich zeigen."""
        self._lock = Lock()
        self._runs: dict[str, Run] = {}
        """Je Büro das letzte. Zwei zugleich gibt es dort nie."""
        self._lasted: dict[str, float] = {}
        """Je Büro, wie viele Sekunden das letzte dauerte, das fertig wurde."""
        self._closing = False
        self._threads: list[Thread] = []

    def running(self, office: str) -> Run | None:
        """Was hier gerade läuft, von selbst oder nach einem Klick."""
        run = self._runs.get(office)
        return run if run and run.result is None else None

    def all_running(self) -> Mapping[str, Run]:
        return {office: run for office, run in list(self._runs.items()) if run.result is None}

    def lasted(self, office: str) -> float | None:
        return self._lasted.get(office)

    async def look(self, office: str, number: int) -> Offer:
        """Fragt nur diesen PC. Wirft `UnknownOfficeError` und was das Board wirft."""
        return await self._offer(office, number, asks=False)

    async def offers(self, office: str, numbers: Collection[int]) -> Mapping[int, Offer]:
        """Wie `look` für viele Karten auf einmal, aber nur die mit einem offenen Branch. Leer, wo
        sich Git nicht lesen lässt."""
        check = self._office(office).merging.check
        try:
            view = await self._branching.look(office, 1)
        except RepositoryError:
            return {}
        found: dict[int, Offer] = {}
        for number in numbers:
            if _rows(view, number):
                detail = await asyncio.to_thread(self._board.card, office, number)
                bare = Offer(check=check, main=_main(view))
                found[number] = await self._branch(office, detail, view, bare, asks=False)
        return found

    async def still_good(self, office: str, number: int, approved: datetime) -> str | None:
        """Der Branch der Karte, wenn ihr „gut“ von damals noch gilt und niemand mehr daran sitzt:
        Seither kam höchstens der Hauptbranch herein."""
        try:
            view = await self._branching.look(office, 1)
        except RepositoryError:
            return None
        rows = _rows(view, number)
        if len(rows) != 1 or _unfinished(rows[0]) or self._busy_there(office, rows[0]):
            return None
        branch = rows[0].state.branch.name or ""
        good = await self._still_checked(self._office(office), branch, approved)
        return branch if good else None

    async def begin(
        self, office: str, number: int, *, unchecked: bool, queued: Queued | None = None
    ) -> None:
        """Wirft wie `look`, dazu `NotReadyError` und `UncheckedError`."""
        place = self._office(office)
        offer = await self._offer(office, number, asks=True)
        if offer.branch is None or offer.missing or offer.commit:
            raise NotReadyError(offer.missing or sentence("merge.nothing_open", number=str(number)))
        if not (offer.check or unchecked):
            raise UncheckedError(sentence("merge.unchecked"))
        detail = await asyncio.to_thread(self._board.card, office, number)
        approval = approved_by(detail.entries)
        if approval is None:  # Eben erst nahm es jemand zurück.
            raise NotReadyError(sentence("merge.not_approved", number=str(number)))
        title = detail.card.texts.title
        say = speaking(place.language)
        wanted = Wanted(
            branch=offer.branch,
            tip=offer.tip,
            message=say(sentence("merge.message", number=str(number), title=title)),
            ticket=str(number),
            check=offer.check or None,
            limit=place.merging.minutes * 60,
            approved=approval.at,
            blames=queued is not None,
        )
        course = Course(_Checking(self._board, office, number, approval.at))
        run = Run(number, title, offer.branch, offer.main, course, self._now(), queued)
        await asyncio.to_thread(self._start, place, wanted, run)

    def cancel(self, office: str, number: int) -> None:
        """Wirft `NotReadyError`, wenn nichts mehr abzubrechen ist."""
        run = self._run(office, number)
        if run is None or run.result is not None:
            raise NotReadyError(sentence("merge.not_running"))
        if not run.course.cancel():
            raise NotReadyError(sentence("merge.too_late"))

    def resume(self, office: Office) -> None:
        """Einmal nach dem Start, für den Fall, dass das Büro mittendrin endete."""
        with self._lock:
            if office.id in self._runs:
                return  # Der Nutzer war schneller, und der räumt selbst auf.
            who = THE_OFFICE if office.merging.alone else USER
            self._merger.resume(office, lambda landing: self._note(office.id, landing, who))

    def close(self) -> None:
        """Bricht ab, was noch nicht pusht, und wartet kurz, bis aufgeräumt ist."""
        self._closing = True
        for run in self._runs.values():
            run.course.cancel()
        for thread in self._threads:
            thread.join(_FAREWELL)

    def _start(self, office: Office, wanted: Wanted, run: Run) -> None:
        thread = Thread(target=self._merge, args=(office, wanted, run), name="merge", daemon=True)
        with self._lock:
            before = self._runs.get(office.id)
            if before and before.result is None:
                raise NotReadyError(sentence("merge.busy", number=str(before.card)))
            if run.queued and (self._closing or not run.queued.wanted()):
                raise NotReadyError(sentence("merge.not_wanted"))
            self._runs[office.id] = run
            self._threads = [each for each in self._threads if each.is_alive()] + [thread]
            thread.start()

    def _merge(self, office: Office, wanted: Wanted, run: Run) -> None:
        result = self._result(office, wanted, run)
        if isinstance(result, Merged):
            self._lasted[office.id] = (self._now() - run.begun).total_seconds()
        try:
            if run.queued and not self._closing:
                run.queued.ended(run, result)
        except Exception:  # sonst sähe es aus, als liefe es noch
            logger.exception("Nach dem Zusammenführen")
        finally:
            run.result = result
        self._changed()

    def _result(self, office: Office, wanted: Wanted, run: Run) -> Merged | MergeError:
        def landed(landing: Landing) -> None:
            self._note(office.id, landing, THE_OFFICE if run.queued else USER)

        try:
            return self._merger.merge(
                office, wanted, run.course, landed, lambda: self._is_free(office.id)
            )
        except MergeError as error:
            return error
        except BoardError as error:
            why = sentence("merge.not_noted", trouble=error.problem)
            return MergeError(Failure.TROUBLE, why)
        except Exception as error:
            logger.exception("Zusammenführen")
            why = sentence("merge.unexpected", error=type(error).__name__)
            return MergeError(Failure.TROUBLE, why)

    def _note(self, office: str, landing: Landing, who: Actor) -> None:
        try:
            self._board.merged(office, int(landing.ticket), landing.commit, who)
        except RefusedError as error:
            # Gibt es die Karte nicht mehr, bliebe der Vermerk sonst ewig offen, und an ihm
            # scheiterte jedes weitere Zusammenführen.
            logger.warning("Karte %s bekommt keinen Vermerk mehr: %s", landing.ticket, error)
        self._changed()

    def _is_free(self, office: str) -> bool:
        """Ob im Hauptordner gerade niemand arbeitet."""
        checkout = self._readings().checkouts.get(office)
        if checkout is None:
            return False
        worktrees = checkout.repository.worktrees
        people = self._people(office)
        home = [each for each in worktrees if each.main]
        return not any(is_busy(each) for place in home for each in seated(place, worktrees, people))

    def _office(self, office: str) -> Office:
        found = next((each for each in self._readings().offices if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        return found

    def _run(self, office: str, number: int) -> Run | None:
        run = self._runs.get(office)
        return run if run and run.card == number else None

    async def _offer(self, office: str, number: int, *, asks: bool) -> Offer:
        place = self._office(office)
        run = self._run(office, number)
        check = place.merging.check
        if run and run.result is None:
            return Offer(run.branch, check=check, run=run)
        detail = await asyncio.to_thread(self._board.card, office, number)
        if commit := merged_with(detail.entries):
            return Offer(commit=commit, check=check, run=run)
        try:
            view = await self._branching.look(office, 1)
            bare = Offer(check=check, run=run, main=_main(view))
            return await self._branch(office, detail, view, bare, asks=asks)
        except RepositoryError as error:
            # Ein Projekt ohne Git ist ganz normal. Dort gibt es nichts zu sagen.
            known = self._readings().checkouts.get(office)
            missing = sentence("git.unreadable", trouble=error.why) if known else None
            return Offer(missing=missing, check=check, run=run)

    async def _branch(
        self, office: str, detail: CardDetail, view: GitView, bare: Offer, *, asks: bool
    ) -> Offer:
        """`bare`: was schon ohne Branch zu sagen ist."""
        rows = _rows(view, detail.card.number)
        if len(rows) != 1:
            names = ", ".join(row.state.branch.name or "" for row in rows)
            missing = sentence("merge.several", branches=names) if rows else None
            return replace(bare, missing=missing)
        [row] = rows
        branch = row.state.branch.name or ""
        missing, stale, page = _missing(detail, row) or self._busy_there(office, row), False, None
        approval = approved_by(detail.entries)
        if not missing and approval and await self._went_on(office, approval.at, row):
            missing, stale = sentence("merge.went_on", branch=branch), True
        if self._connecting and not missing:
            missing, page = await self._connecting.request(office, branch, asks=asks)
        if self._connecting and _is_protected(bare.run):
            page = page or await self._connecting.compare(office, bare.main, branch)
        return replace(
            bare,
            branch=branch,
            tip=row.state.branch.tip,
            missing=missing,
            page=page,
            stale=stale,
        )

    async def _went_on(self, office: str, approved: datetime, row: BranchRow) -> bool:
        """Ob nach dem „gut“ mehr hereinkam als der Hauptbranch. Weiß Git es nicht mehr, zählt das
        Datum."""
        state = row.state
        good = await self._still_checked(self._office(office), state.branch.name or "", approved)
        return (state.committed or state.last.at) > approved if good is None else not good

    async def _still_checked(self, office: Office, branch: str, approved: datetime) -> bool | None:
        return await asyncio.to_thread(self._merger.still_checked, office, branch, approved)

    def _busy_there(self, office: str, row: BranchRow) -> Sentence | None:
        checkout = self._readings().checkouts.get(office)
        if row.place is None or checkout is None:
            return None
        worktrees = checkout.repository.worktrees
        busy = [
            each for each in seated(row.place, worktrees, self._people(office)) if is_busy(each)
        ]
        return sentence("merge.someone_there", who=busy[0].name) if busy else None

    def _people(self, office: str) -> list[Person]:
        return [person for person in self._readings().people if person.office == office]


def _missing(detail: CardDetail, row: BranchRow) -> Sentence | None:
    """Was sich hier schon sehen lässt. Genau sieht das Git nach, bevor es beginnt."""
    if detail.card.column is not Column.DONE or approved_by(detail.entries) is None:
        return sentence("merge.not_approved", number=str(detail.card.number))
    return _unfinished(row)


def _unfinished(row: BranchRow) -> Sentence | None:
    branch, state = row.state.branch.name or "", row.state
    if state.unpushed is None:
        return sentence("merge.no_origin")
    if row.place and row.place.changed:
        return sentence("merge.uncommitted", branch=branch, count=row.place.changed)
    return sentence("merge.not_pushed", branch=branch) if state.unpushed else None


def _rows(view: GitView, number: int) -> list[BranchRow]:
    """Die offenen Branches der Karte."""
    return [
        row
        for row in view.rows
        if row.card == number and row.state.branch.name and not row.state.branch.taken
    ]


def _main(view: GitView) -> str:
    return (view.main and view.main.branch.name) or "main"  # kein Text: So heißt er meist.


def _is_protected(run: Run | None) -> bool:
    error = run.result if run else None
    return isinstance(error, MergeError) and error.failure is Failure.PROTECTED
