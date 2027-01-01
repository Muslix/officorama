"""Die Quelle „Limit“ am echten PC: Stand der Statuszeile, dazu die Vorhersage.

Auf den meisten PCs schreibt ihn niemand auf, und mit einem API-Schlüssel gibt es keinen. Das ist
kein Ausfall: Die Ansicht „Verbrauch“ sagt dann, warum dort nichts steht.
"""

from officorama.buero.domain.readings import Limit, Limits
from officorama.buero.ports.sources import Reading, SourceError
from officorama.verbrauch.application.limit_watch import LimitWatch
from officorama.verbrauch.domain.limit import GaugeError, NoGaugeError, Window
from officorama.verbrauch.domain.limit import Limits as Watched


class AccountLimits:
    name = "Limit"
    interval = 10.0

    def __init__(self, watch: LimitWatch) -> None:
        self._watch = watch
        self._latest: Limits | None = None
        self._known = False
        """War er schon einmal zu lesen, fehlt jetzt wirklich etwas."""

    def latest(self) -> Limits | None:
        """Für die Warnungen; `None`, wenn wir den Stand gerade nicht kennen."""
        return self._latest

    def read(self) -> Reading[Limits | None]:
        try:
            look = self._watch.look()
        except GaugeError as error:
            self._latest = None
            if isinstance(error, NoGaugeError) and not self._known:
                return Reading(None)
            raise SourceError(error.why) from error
        limits = Limits(
            week=_limit(look.limits, Window.WEEK),
            five_hours=_limit(look.limits, Window.FIVE_HOURS),
            measured=look.limits.measured,
        )
        self._latest, self._known = limits, True
        return Reading(limits, hint=look.hint)


def _limit(limits: Watched, window: Window) -> Limit | None:
    limit = limits.windows.get(window)
    if limit is None:
        return None
    pace = limit.pace
    return Limit(
        limit.percent,
        limit.resets_at,
        per_hour=pace.per_hour if pace else None,
        used_up_at=pace.used_up_at if pace else None,
    )
