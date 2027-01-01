"""Was die Sitzungen an Werkzeugen benutzt haben, aus dem Kassenbuch (docs/adr/0019)."""

from collections.abc import Callable, Mapping

from officorama.buero.domain.spending import Former
from officorama.buero.ports.slimming import Calls
from officorama.steuerung.domain.slim import Call
from officorama.verbrauch.domain.booking import LedgerError, Used


class CountedCalls:
    def __init__(
        self, used: Callable[[str], Used | None], known: Callable[[], Mapping[str, Former]]
    ) -> None:
        self._used = used
        self._known = known

    def calls(self, office: str) -> Calls | None:
        try:
            used = self._used(office)
        except LedgerError:
            return None  # Warum, steht schon oben bei der Quelle „Verbrauch“.
        if used is None:
            return None
        sessions = {
            session: {Call(tool, which): count for (tool, which), count in counted.items()}
            for session, counted in used.sessions.items()
        }
        return Calls(used.since, sessions)

    def known(self) -> Mapping[str, Former]:
        return self._known()
