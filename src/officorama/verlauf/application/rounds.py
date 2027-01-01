"""Legt bei jedem Meeting die Zahlen der Runde ab, damit man über Monate vergleichen kann.

Protokolle löscht Claude Code nach 30 Tagen. Danach weiß nur noch diese Ablage davon.
"""

import logging
from collections.abc import Callable
from datetime import datetime

from officorama.verlauf.application.as_json import KEPT_IN, report_as_json
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.report import Report
from officorama.verlauf.ports.storage import Round, RoundArchive

logger = logging.getLogger(__name__)


class RoundKeeper:
    def __init__(
        self,
        archive: RoundArchive,
        examine: Callable[[str, Period], Report],
        start: Callable[[Callable[[], None]], object],
    ) -> None:
        self._archive = archive
        self._examine = examine
        self._start = start
        """Führt etwas nebenher aus: Ganze Protokolle zu lesen dauert manchmal eine halbe Minute."""
        self._seen: dict[str, int] = {}

    def see(self, project: str, number: int, at: datetime) -> None:
        """Dieses Meeting ist das letzte. Darf man beliebig oft sagen.

        Die erste, die wir sehen, bekommt keine Zahlen: Wann sie begann, wissen wir nicht. Lief das
        Büro während eines Meetings nicht, endet die Runde, wenn es wieder läuft.
        """
        if self._seen.get(project) == number:
            return
        kept = self._archive.rounds(project)
        if not kept:
            self._archive.keep(Round(project, number, at, at, None))
        elif number > kept[-1].number and at > kept[-1].end:
            period = Period(kept[-1].end, at)
            self._start(lambda: self._keep(project, number, period))
        self._seen[project] = number

    def _keep(self, project: str, number: int, period: Period) -> None:
        try:
            numbers = report_as_json(self._examine(project, period), KEPT_IN)
            self._archive.keep(Round(project, number, period.begin, period.end, numbers))
        except Exception:  # Beim nächsten Start versucht das Büro es noch einmal.
            logger.exception("Die Zahlen von Runde %s ließen sich nicht ablegen", number)
