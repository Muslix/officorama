"""Aktualisieren und zurückgehen, ohne dass dabei ein Start verloren geht (Spec 12)."""

from collections.abc import Callable, Sequence

from officorama.buero.application.mustering import Mustering
from officorama.buero.application.starting import Starting
from officorama.buero.domain.known_settings import LOOK_FOR_UPDATES
from officorama.buero.ports.settings import SettingsMemory
from officorama.fassung.application.updating import Updating, Versions
from officorama.fassung.domain.updating import Loss
from officorama.fassung.ports.door import Door


class Doorway(Door):
    """Zu ist sie erst, wenn weder jemand startet noch ein festes Team nach und nach kommt."""

    def __init__(self, starting: Starting, mustering: Mustering) -> None:
        self._starting = starting
        self._mustering = mustering

    def shut(self) -> bool:
        return not self._mustering.under_way and self._starting.shut()

    def open(self) -> None:
        self._starting.open()


class Versioning:
    def __init__(
        self,
        updating: Updating,
        starting: Starting,
        mustering: Mustering,
        settings: SettingsMemory | None,
    ) -> None:
        self._updating = updating
        self._door = Doorway(starting, mustering)
        self._settings = settings

    def versions(self) -> Versions:
        """Fragt jemand danach, sieht das Büro ab und zu von selbst nach, wenn der Nutzer das nicht
        abgeschaltet hat."""
        wanted = self._settings and self._settings.chosen(LOOK_FOR_UPDATES)
        return self._updating.versions(look=wanted is not False)

    def look(self) -> None:
        self._updating.look()

    def put_off(self, version: str) -> None:
        self._updating.put_off(version)

    def understood(self) -> None:
        self._updating.understood()

    def losses(self) -> Sequence[Loss]:
        return self._updating.losses()

    def update(self, version: str, leave: Callable[[], None]) -> None:
        self._updating.update(version, self._door, leave)

    def back(self, version: str, leave: Callable[[], None]) -> None:
        self._updating.back(version, self._door, leave)
