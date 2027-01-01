"""Nach neuen Fassungen sehen, aktualisieren und zurückgehen (docs/adr/0058-fassungen.md)."""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import Lock, Thread

from officorama.fassung.domain.release import News, Release, news
from officorama.fassung.domain.updating import Loss, Notes, Progress, Step, UpdateError
from officorama.fassung.domain.version import Version
from officorama.fassung.ports.door import Door
from officorama.fassung.ports.shelf import Shelf
from officorama.fassung.ports.workshop import Workshop
from officorama.shared.language import Sentence, sentence

logger = logging.getLogger(__name__)

AGAIN = timedelta(hours=6)
"""So oft sieht das Büro von selbst nach, solange jemand die Seite offen hat."""
STAYS = 180
"""Sekunden. Länger als das Umschalten auf das Ende des Büros wartet."""
PATIENCE = 60
"""So viele Sekunden wartet das Umschalten, bis niemand mehr startet."""


@dataclass(frozen=True, slots=True)
class Versions:
    """Alles, was die Seite dazu zeigt."""

    now: datetime
    running: str
    news: News | None
    put_off: bool
    """Der Nutzer hat bei dieser Version „Später“ gesagt."""
    looked: datetime | None
    looking: bool
    unseen: str | Sentence | None
    """Warum sich nicht nachsehen ließ."""
    progress: Progress
    notes: Notes


def aside(action: Callable[[], None]) -> None:
    Thread(target=action, name="fassung", daemon=True).start()


class Updating:
    """Aus jedem Thread. Es arbeitet immer nur an einem zugleich."""

    def __init__(
        self,
        shelf: Shelf,
        workshop: Workshop,
        now: Callable[[], datetime],
        run: Callable[[Callable[[], None]], None] = aside,
        sleep: Callable[[float], None] = time.sleep,
        *,
        by_itself: bool = True,
    ) -> None:
        """Ohne `by_itself` sieht es nur nach, wenn der Nutzer es verlangt."""
        self._shelf = shelf
        self._workshop = workshop
        self._now = now
        self._run = run
        self._sleep = sleep
        self._by_itself = by_itself
        self._lock = Lock()
        self._news: News | None = None
        self._looked: datetime | None = None
        self._looking = False
        self._unseen: str | Sentence | None = None
        self._progress = Progress()
        self._tidied = False

    def versions(self, *, look: bool = False) -> Versions:
        """`look`: Ist es an der Zeit, sieht es nebenher nach."""
        self._tidy()
        due = self._looked is None or self._now() - self._looked >= AGAIN
        if look and due and self._by_itself:
            self.look()
        notes = self._workshop.notes()
        return Versions(
            now=self._now(),
            running=self._workshop.running,
            news=self._news,
            put_off=self._news is not None and str(self._news.release.version) == notes.later,
            looked=self._looked,
            looking=self._looking,
            unseen=self._unseen,
            progress=self._progress,
            notes=notes,
        )

    def look(self) -> None:
        """Sieht nebenher nach. Läuft das schon, geschieht nichts."""
        with self._lock:
            if self._looking:
                return
            self._looking = True
        self._run(self._look)

    def put_off(self, version: str) -> None:
        self._workshop.put_off(version)

    def understood(self) -> None:
        """Der Nutzer hat gelesen, wie es ausging."""
        self._workshop.forget_report()
        with self._lock:
            if self._progress.step is None:
                self._progress = Progress()

    def update(self, version: str, door: Door, leave: Callable[[], None]) -> None:
        """Beginnt nebenher. `leave` schließt das Büro, sobald alles bereitliegt.

        Wirft `UpdateError`, wenn es gar nicht erst beginnt.
        """
        found = self._news
        if found is None or str(found.release.version) != version:
            raise UpdateError(sentence("update.other_version"))
        self._begin(Step.LOADING, version, door)
        self._run(lambda: self._carefully(lambda: self._update(found.release, door, leave), door))

    def losses(self) -> Sequence[Loss]:
        """Wirft `UpdateError`."""
        self._previous()
        return self._workshop.losses()

    def back(self, version: str, door: Door, leave: Callable[[], None]) -> None:
        """Zur vorigen Fassung, sonst wie `update`."""
        if self._previous() != version:
            raise UpdateError(sentence("update.other_version"))
        self._begin(Step.SWITCHING, version, door)
        self._run(lambda: self._carefully(lambda: self._back(door, leave), door))

    def _previous(self) -> str:
        previous = self._workshop.notes().previous
        if previous is None:
            raise UpdateError(sentence("update.no_previous"))
        return previous.version

    def _begin(self, step: Step, version: str, door: Door) -> None:
        """Startet gerade jemand, beginnt es gar nicht erst."""
        with self._lock:
            if self._progress.step is not None:
                raise UpdateError(sentence("update.under_way"))
            if not door.shut():
                raise UpdateError(sentence("update.somebody_starts"))
            # Solange alles vorbereitet wird, darf wieder jemand starten.
            door.open()
            self._progress = Progress(step, version)

    def _update(self, release: Release, door: Door, leave: Callable[[], None]) -> None:
        workshop = self._workshop
        if not workshop.is_ready(release):
            for step, work in (
                (Step.LOADING, workshop.load),
                (Step.SETTING_UP, workshop.set_up),
                (Step.TRYING, workshop.try_out),
            ):
                self._at(step)
                work(release)
        self._at(Step.SAVING)
        self._shut(door)
        saved = workshop.save()
        self._at(Step.SWITCHING)
        workshop.switch(release, saved)
        self._leave(leave)

    def _back(self, door: Door, leave: Callable[[], None]) -> None:
        self._shut(door)
        self._workshop.back()
        self._leave(leave)

    def _leave(self, leave: Callable[[], None]) -> None:
        """Danach endet das Programm und dieser Thread mit ihm. Lebt er dann noch, hat auch das
        Umschalten aufgegeben, und hier geht es weiter wie zuvor. Nur die Vorführung lebt weiter."""
        leave()
        self._sleep(STAYS)
        raise UpdateError(sentence("update.failed_busy"))

    def _carefully(self, work: Callable[[], None], door: Door) -> None:
        try:
            work()
        except Exception as error:
            why = error.why if isinstance(error, UpdateError) else sentence("update.unexpected")
            logger.warning("Aktualisieren ging nicht", exc_info=True)
            with self._lock:
                self._progress = replace(self._progress, step=None, trouble=why)
        else:
            self._progress = Progress()
        finally:
            door.open()

    def _shut(self, door: Door) -> None:
        for _ in range(PATIENCE):
            if door.shut():
                return
            self._sleep(1)
        raise UpdateError(sentence("update.somebody_starts"))

    def _at(self, step: Step) -> None:
        with self._lock:
            self._progress = replace(self._progress, step=step)

    def _look(self) -> None:
        try:
            running = Version.at_least(self._workshop.running)
            self._news, self._unseen = news(self._shelf.releases(), running), None
        except UpdateError as error:
            logger.info("Nach neuen Fassungen ließ sich nicht sehen: %s", error)
            self._unseen = error.why
        finally:
            self._looked, self._looking = self._now(), False

    def _tidy(self) -> None:
        with self._lock:
            before, self._tidied = self._tidied, True
        if not before:
            self._run(self._workshop.tidy)
