"""Der erste Start am echten PC."""

from collections.abc import Callable

from officorama.buero.adapters.own_files import Settings
from officorama.buero.ports.first_start import FirstStart, Surroundings
from officorama.steuerung.domain.readiness import Readiness


class OwnFirstStart(FirstStart):
    def __init__(
        self, settings: Settings, surroundings: Surroundings, look: Callable[[], Readiness]
    ) -> None:
        self._settings = settings
        self._surroundings = surroundings
        self._look = look

    @property
    def surroundings(self) -> Surroundings:
        return self._surroundings

    def never_opened(self) -> bool:
        return self._settings.never_opened()

    def claude(self) -> Readiness:
        return self._look()
