"""Neues und Urteile je Mediathek: aus dem Speicher holen, nachführen, ändern, behalten."""

import logging
from collections import defaultdict
from collections.abc import Callable, Collection, Mapping
from datetime import datetime
from threading import Lock

from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.verdicts import (
    Memo,
    Posted,
    Verdict,
    Waiting,
    caught_up,
    delivered,
    first_look,
    judged,
    returned,
    seen,
    sent,
    waiting,
)
from officorama.mediathek.ports.appraisals import AppraisalMemory

logger = logging.getLogger(__name__)


class _Place:
    def __init__(self) -> None:
        self.looking = Lock()
        """Lesen und Nachführen in einem: Käme eine ältere Liste nach einer neueren an, gälte alles
        darin als geändert. Je Projekt einer, denn ein Laufwerk kann hängen."""
        self.changing = Lock()
        self.read = False
        """Ob `memo` gilt."""
        self.memo: Memo | None = None
        """`None`: Der Nutzer hat diese Mediathek noch nie geöffnet."""
        self.unsaved = False


class Appraisals:
    """Aus jedem Thread. `place` ist der Ordner eines Projekts."""

    def __init__(self, memory: AppraisalMemory, now: Callable[[], datetime]) -> None:
        self._memory = memory
        self._now = now
        self._places: defaultdict[str, _Place] = defaultdict(_Place)

    def look(
        self, place: str, read: Callable[[], Library], order: Order, *, opened: bool
    ) -> tuple[Library, Memo | None]:
        """Liest die Mediathek und führt nach, was sich getan hat. `opened`: Der Nutzer sieht sie
        sich an, und beim ersten Mal gilt darum alles als gesehen. Sonst bleibt es bei `None`.

        `None` auch, solange nicht zu lesen ist, was wir uns gemerkt haben. Wirft, was `read` wirft.
        """
        here = self._places[place]
        with here.looking:
            library = read()
            with here.changing:
                try:
                    before = self._load(place, here)
                except OSError:
                    return library, None
                if before is None and not opened:
                    return library, None
                after = (
                    caught_up(before, library, order, self._now())
                    if before
                    else first_look(library, order)
                )
                if after != before or here.unsaved:
                    self._keep(place, here, after)
                return library, after

    def known(self, place: str) -> bool:
        """Ob der Nutzer sie je geöffnet hat. Wirft `OSError`."""
        here = self._places[place]
        with here.changing:
            return self._load(place, here) is not None

    def waiting(self, place: str) -> Waiting | None:
        """Was nach dem letzten Blick neu ist. Liest nichts und wartet auf niemanden."""
        memo = self._places[place].memo
        return waiting(memo) if memo else None

    def memo(self, place: str) -> Memo:
        """Leer, solange er sie nie geöffnet hat. Wirft `OSError`."""
        here = self._places[place]
        with here.changing:
            return self._load(place, here) or Memo()

    def seen(self, place: str, stamps: Mapping[str, str]) -> None:
        """Wirft `OSError`, wenn wir gar nicht wissen, was neu ist."""
        here = self._places[place]
        with here.changing:
            before = self._load(place, here) or Memo()
            after = seen(before, stamps)
            if after != before:
                self._keep(place, here, after)

    def judge(self, place: str, entry: str, stamp: str, wanted: Verdict | None) -> None:
        """Siehe `judged`. Wirft `OSError`, wenn es sich nicht speichern lässt; dann gilt noch, was
        vorher galt."""
        here = self._places[place]
        with here.changing:
            before = self._load(place, here) or Memo()
            after = judged(before, entry, stamp, wanted)
            if after != before:
                self._memory.save(place, after)
                here.memo, here.unsaved = after, False

    def sent(
        self, place: str, verdicts: Mapping[str, Verdict], posted: Posted | None = None
    ) -> None:
        """Siehe `sent`."""
        here = self._places[place]
        with here.changing:
            memo = self._load(place, here) or Memo()
            self._keep(place, here, sent(memo, verdicts, self._now(), posted))

    def awaited(self) -> frozenset[Posted]:
        """Nachrichten mit Urteilen, die noch warten, aus allem, was schon gelesen ist."""
        memos = [here.memo for here in tuple(self._places.values()) if here.memo]
        return frozenset[Posted]().union(*(memo.awaited for memo in memos))

    def delivered(self, letters: Collection[Posted]) -> None:
        self._settle(lambda memo: delivered(memo, letters))

    def returned(self, letters: Collection[Posted]) -> None:
        self._settle(lambda memo: returned(memo, letters))

    def _settle(self, settle: Callable[[Memo], Memo]) -> None:
        for place, here in tuple(self._places.items()):
            with here.changing:
                after = here.memo and settle(here.memo)
                if after and after != here.memo:
                    self._keep(place, here, after)

    def _load(self, place: str, here: _Place) -> Memo | None:
        if not here.read:
            here.memo = self._memory.load(place)
            here.read = True
        return here.memo

    def _keep(self, place: str, here: _Place, memo: Memo) -> None:
        """Gilt auch, wenn es sich nicht speichern lässt: Was hinausging, ging hinaus. Der nächste
        Blick versucht es wieder."""
        here.memo = memo
        try:
            self._memory.save(place, memo)
        except OSError:
            if not here.unsaved:
                logger.warning("Urteile ließen sich nicht speichern", exc_info=True)
            here.unsaved = True
        else:
            here.unsaved = False
