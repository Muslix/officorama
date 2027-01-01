"""Pull Requests und Prüfungen, so selten gefragt, wie es geht (docs/spec.md, 3.16)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from threading import Lock

from officorama.git.domain.refusals import ForgeError, LimitError, LoginError
from officorama.git.domain.remote import Remote, Service
from officorama.git.domain.requests import Seen
from officorama.git.ports.forge import Forge, Keyring

FRESH = timedelta(minutes=2)
"""So lange gilt, was ein Dienst sagte. Vorher fragen wir ihn nicht noch einmal."""


@dataclass(slots=True)
class _Entry:
    lock: Lock = field(default_factory=Lock)
    seen: Seen = field(default_factory=Seen)
    asked: datetime | None = None
    """Wann zuletzt eine Anfrage hinausging."""


class Desks:
    """Aus jedem Thread. Fragen zwei zugleich, geht eine Anfrage hinaus, und beide bekommen die
    Antwort."""

    def __init__(
        self, forges: Mapping[Service, Forge], keyring: Keyring, now: Callable[[], datetime]
    ) -> None:
        self._forges = forges
        self._keyring = keyring
        self._now = now
        self._entries: dict[Remote, _Entry] = {}
        self._paused: dict[str, LimitError] = {}
        """Je Server, der vorerst nicht mehr gefragt werden will, bis wann und mit welchem Grund."""

    def look(self, remote: Remote, *, fresh: bool = False) -> Seen:
        """Wartet auf das Netz, wenn das Letzte zu alt ist. Der alte Stand bleibt, bis es einen
        neuen gibt; `trouble` sagt dann, warum. `fresh`: Auch das Letzte von eben reicht nicht.
        Will der Server vorerst nicht gefragt werden, bleibt es trotzdem dabei."""
        entry = self._entries.setdefault(remote, _Entry())
        with entry.lock:
            if fresh or self._due(entry):
                pause = self._pause(remote)
                entry.seen = _resting(entry.seen, pause) if pause else self._asked(entry, remote)
            return entry.seen

    def latest(self, remote: Remote) -> Seen:
        """Was zuletzt bekannt war. Fragt niemanden."""
        entry = self._entries.get(remote)
        return entry.seen if entry else Seen()

    def has_token(self, server: str) -> bool:
        """Dies und die beiden darunter werfen `KeyringError`."""
        return self._keyring.read(server) is not None

    def sign_in(self, server: str, token: str) -> None:
        self._keyring.keep(server, token)
        self._ask_again(server)

    def sign_out(self, server: str) -> None:
        self._keyring.forget(server)
        self._ask_again(server)

    def _ask_again(self, server: str) -> None:
        """Mit anderer Anmeldung gilt die Antwort von eben nicht mehr."""
        for remote, entry in tuple(self._entries.items()):
            if remote.server == server:
                entry.asked = None

    def _pause(self, remote: Remote) -> LimitError | None:
        pause = self._paused.get(remote.server)
        return pause if pause and self._now() < pause.until else None

    def _due(self, entry: _Entry) -> bool:
        now = self._now()
        # Stellt jemand die Uhr zurück, warten wir nicht, bis sie wieder dort ist.
        return entry.asked is None or not timedelta() <= now - entry.asked < FRESH

    def _asked(self, entry: _Entry, remote: Remote) -> Seen:
        before, entry.asked = entry.seen, self._now()
        try:
            desk = self._forges[remote.service].look(remote)
        except LoginError as error:
            if not error.asked:
                entry.asked = None  # Es ging nichts hinaus: Sobald er angemeldet ist, geht es los.
            return replace(before, trouble=error.why, signed_out=True)
        except LimitError as error:
            self._paused[remote.server] = error
            return _resting(before, error)
        except ForgeError as error:
            return replace(before, trouble=error.why, signed_out=False)
        return Seen(desk, self._now(), broken=before.still_broken(desk.runs))


def _resting(seen: Seen, pause: LimitError) -> Seen:
    return replace(seen, trouble=pause.why, signed_out=False)
