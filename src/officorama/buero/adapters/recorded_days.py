"""Zum Zurückblättern am echten PC: der Verlauf und das Kassenbuch."""

from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from officorama.buero.adapters.project_spending import consumption
from officorama.buero.domain.commits import names_card
from officorama.buero.domain.marks import WHOLE_PC
from officorama.buero.domain.needs import Needs, needs_of
from officorama.buero.domain.readings import Office, Offices
from officorama.buero.domain.spending import Consumption, Former, total
from officorama.buero.ports.daybook import Daybook
from officorama.buero.ports.sources import SourceError
from officorama.sitzungen.domain.fit import Doubt, too_small
from officorama.verbrauch.domain.booking import LedgerError, Sums
from officorama.verlauf.application.looking_back import LookingBack
from officorama.verlauf.domain.days import Day, Findings, News
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import HistoryError, Said


class RecordedDays(Daybook):
    def __init__(
        self,
        history: LookingBack,
        flush: Callable[[], None],
        sums: Callable[[str, datetime], Sums],
        doubts: Callable[[], Mapping[str, Doubt]],
        now: Callable[[], datetime],
        midnight: Callable[[date], datetime],
        recall: Callable[[Said], str | None],
        known: Callable[[], Mapping[str, Former]],
    ) -> None:
        """`flush` schreibt auf, was noch nicht in der Datei steht. `sums` ist das Kassenbuch eines
        Büros, `doubts` sagt, wo es zu wenig nennt. `midnight` sagt, wann ein Tag begann.
        `recall` sucht eine Nachricht im Protokoll. `known` nennt je Sitzung, wem sie gehört."""
        self._history = history
        self._flush = flush
        self._sums = sums
        self._doubts = doubts
        self._now = now
        self._midnight = midnight
        self._recall = recall
        self._known = known

    def day(self, offices: Offices, day: date) -> Day:
        period = Period(self._midnight(day), self._midnight(day + timedelta(days=1)))
        with self._reading():
            return self._history.day([office.folder for office in offices], period)

    def search(self, offices: Offices, words: str) -> Findings:
        with self._reading():
            return self._history.search([office.folder for office in offices], words, self._now())

    def commits(self, offices: Offices, card: int) -> Findings:
        with self._reading():
            return self._history.commits(
                [office.folder for office in offices],
                lambda title: names_card(title, card),
                self._now(),
            )

    def message(self, offices: Offices, message: str) -> Said | None:
        with self._reading():
            return self._history.message([office.folder for office in offices], message)

    def whole(self, said: Said) -> str | None:
        return self._recall(said)

    def news(self, offices: Offices, since: datetime) -> News:
        projects = [*(office.folder for office in offices), WHOLE_PC]
        with self._reading():
            return self._history.news(projects, since, self._now())

    def needs(self, office: Office, since: datetime) -> Needs:
        with self._reading():
            found = self._history.footprints(office.folder, since, self._now())
        return needs_of(found, {each.person: each.role for each in self._known().values()})

    def spent(self, offices: Offices, since: datetime) -> Consumption | None:
        try:
            sums = {office.id: self._sums(office.id, since) for office in offices}
            doubts = self._doubts()
        except LedgerError:  # Noch nicht gelesen. Was das Kassenbuch hat, sagt die Quelle.
            return None
        if any(too_small(doubts, office, one.sessions, since) for office, one in sums.items()):
            return None
        return total(consumption(each) for one in sums.values() for each in one.sessions.values())

    @contextmanager
    def _reading(self) -> Generator[None]:
        self._flush()
        try:
            yield
        except HistoryError as error:
            raise SourceError(error.why) from error
